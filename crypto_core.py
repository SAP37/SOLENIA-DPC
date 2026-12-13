import base64
import ctypes
import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Callable, Literal, Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

AlgoName = Literal["aes-gcm", "chacha20"]
PBKDF2_ITERATIONS = 600_000

DEFAULT_ENCRYPTED_EXT = ".solenia"
ENCRYPTED_EXT = DEFAULT_ENCRYPTED_EXT
ENCRYPTED_EXTS: tuple[str, ...] = (".solenia", ".enc")

MAX_FAILED_ATTEMPTS = 5
FAILED_WINDOW_SECONDS = 60.0

# Durée d'inactivité (secondes) avant reverrouillage automatique d'un répertoire authentifié
SESSION_TIMEOUT_DEFAULT = 300.0

PROGRAM_ROOT = Path(__file__).resolve().parent
AUTH_STORAGE_DIR = PROGRAM_ROOT / ".log" / "authentication"


class OperationCancelled(Exception):
    """Levée lorsque l'utilisateur annule une opération en cours."""


# ---------------------------------------------------------------------------
# Sessions d'authentification (par répertoire, en mémoire uniquement)
# ---------------------------------------------------------------------------
class GestionnaireSessions:
    """
    Gère les sessions d'accès PAR répertoire.
    - Chaque répertoire a sa propre session (indépendante des autres).
    - Une session expire après `delai` secondes d'INACTIVITÉ.
    - Les sessions ne sont jamais écrites sur disque : fermer puis rouvrir
      l'application impose donc une nouvelle authentification.
    """

    def __init__(self, delai: float = SESSION_TIMEOUT_DEFAULT) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, float] = {}
        self.delai = float(delai)

    @staticmethod
    def _cle(dossier: Path | str) -> str:
        return os.path.normcase(str(Path(dossier).resolve()))

    def ouvrir(self, dossier: Path | str) -> None:
        with self._lock:
            self._sessions[self._cle(dossier)] = time.monotonic()

    def est_actif(self, dossier: Path | str) -> bool:
        k = self._cle(dossier)
        with self._lock:
            t = self._sessions.get(k)
            if t is None:
                return False
            if time.monotonic() - t > self.delai:
                del self._sessions[k]
                return False
            return True

    def toucher(self, dossier: Path | str) -> None:
        """Prolonge la session (activité utilisateur) si elle est encore valide."""
        k = self._cle(dossier)
        with self._lock:
            t = self._sessions.get(k)
            if t is not None and time.monotonic() - t <= self.delai:
                self._sessions[k] = time.monotonic()

    def fermer(self, dossier: Path | str) -> None:
        with self._lock:
            self._sessions.pop(self._cle(dossier), None)

    def fermer_tout(self) -> None:
        with self._lock:
            self._sessions.clear()

    def temps_restant(self, dossier: Path | str) -> float:
        k = self._cle(dossier)
        with self._lock:
            t = self._sessions.get(k)
            if t is None:
                return 0.0
            return max(0.0, self.delai - (time.monotonic() - t))

    def purger_expirees(self) -> list[str]:
        """Supprime les sessions expirées et retourne leurs clés."""
        now = time.monotonic()
        with self._lock:
            expirees = [k for k, t in self._sessions.items() if now - t > self.delai]
            for k in expirees:
                del self._sessions[k]
        return expirees


SESSIONS = GestionnaireSessions()


def _masquer_dossier_windows(path: Path) -> None:
    if os.name == "nt" and path.exists():
        try:
            FILE_ATTRIBUTE_HIDDEN = 0x02
            ctypes.windll.kernel32.SetFileAttributesW(str(path), FILE_ATTRIBUTE_HIDDEN)
        except Exception:
            pass


def _ensure_auth_dir() -> Path:
    AUTH_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    _masquer_dossier_windows(PROGRAM_ROOT / ".log")
    _masquer_dossier_windows(AUTH_STORAGE_DIR)
    return AUTH_STORAGE_DIR


def _dir_token(dossier: Path) -> str:
    resolved = str(dossier.resolve()).lower()
    digest = hashlib.sha256(resolved.encode("utf-8")).hexdigest()[:16]
    safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in dossier.name) or "dir"
    return f"{safe_name}_{digest}"


def obtenir_chemin_guard(dossier: Path) -> Path:
    """Retourne le chemin du fichier vault/guard dans log/authentication (jamais dans le dossier chiffré)."""
    _ensure_auth_dir()
    return AUTH_STORAGE_DIR / f"{_dir_token(dossier)}.vault.json"


def obtenir_chemin_journal(dossier: Path) -> Path:
    """Retourne le chemin du journal dans log/authentication."""
    _ensure_auth_dir()
    return AUTH_STORAGE_DIR / f"{_dir_token(dossier)}.journal.json"


def dossier_a_authentification(dossier: Path) -> bool:
    return obtenir_chemin_guard(dossier).exists()


def etat_authentification(dossier: Path) -> str:
    """
    Retourne l'état de protection d'un répertoire :
      - "aucune" : pas d'authentification activée
      - "active" : authentification activée (la session peut être ouverte ou non)
      - "bloque" : répertoire bloqué (5 échecs en 1 min, ou vault illisible -> fail-closed)
    """
    guard_path = obtenir_chemin_guard(dossier)
    if not guard_path.exists():
        return "aucune"
    try:
        data = json.loads(guard_path.read_text(encoding="utf-8"))
    except Exception:
        return "bloque"
    return "bloque" if data.get("locked") else "active"


def acces_autorise(dossier: Path) -> bool:
    """True si le répertoire n'a pas d'authentification, ou si sa session est ouverte et valide."""
    etat = etat_authentification(dossier)
    if etat == "aucune":
        return True
    if etat == "bloque":
        return False
    return SESSIONS.est_actif(dossier)


def format_error_detail(exc: BaseException, context: str = "") -> str:
    """Garantit un message d'erreur clair et non vide."""
    raw = str(exc).strip()
    exc_name = type(exc).__name__

    if isinstance(exc, InvalidTag):
        base = "Mot de passe incorrect ou données chiffrées altérées (échec d'authentification)."
    elif not raw or raw.lower() == "none":
        base = f"Erreur {exc_name} sans détail fourni."
    else:
        base = raw if exc_name in raw else f"{exc_name} : {raw}"

    return f"[{context}] {base}" if context else base


def get_encrypted_ext(filename: str) -> str | None:
    """Retourne '.solenia' ou '.enc' si le fichier est chiffré, sinon None."""
    for ext in ENCRYPTED_EXTS:
        if filename.endswith(ext):
            return ext
    return None


def _is_encrypted_file(path: Path) -> bool:
    return get_encrypted_ext(path.name) is not None


def _is_ignored_file(path: Path) -> bool:
    name = path.name
    if name.startswith("."):
        return True
    if name.endswith((".tmp", ".part", ".crdownload")):
        return True
    return False


def deriver_cle(secret: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(secret.encode("utf-8"))


def _get_cipher(algo: AlgoName, key: bytes):
    if algo == "aes-gcm":
        return AESGCM(key)
    if algo == "chacha20":
        return ChaCha20Poly1305(key)
    raise ValueError(f"Algorithme non supporté : {algo}")


def chiffrer_octets(plaintext: bytes, secret: str, algo: AlgoName) -> dict:
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = deriver_cle(secret, salt)
    cipher = _get_cipher(algo, key)
    aad = algo.encode("utf-8")
    ciphertext = cipher.encrypt(nonce, plaintext, aad)

    return {
        "algo": algo,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
    }


def dechiffrer_octets(payload: dict, secret: str, algo_attendu: AlgoName) -> bytes:
    algo_enregistre = payload.get("algo")
    if algo_enregistre != algo_attendu:
        raise ValueError(
            f"Algorithme incorrect : chiffré avec '{algo_enregistre}', demandé en '{algo_attendu}'."
        )

    salt = base64.b64decode(payload["salt"])
    nonce = base64.b64decode(payload["nonce"])
    ciphertext = base64.b64decode(payload["ciphertext"])

    key = deriver_cle(secret, salt)
    cipher = _get_cipher(algo_attendu, key)
    aad = algo_attendu.encode("utf-8")
    return cipher.decrypt(nonce, ciphertext, aad)


def enregistrer_journal(dossier: Path, evenement: str, details: dict | None = None) -> Path:
    journal_path = obtenir_chemin_journal(dossier)
    entries = []
    if journal_path.exists():
        try:
            entries = json.loads(journal_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            entries = []
    entries.append(
        {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "dossier": str(dossier.resolve()),
            "evenement": evenement,
            "details": details or {},
        }
    )
    journal_path.write_text(json.dumps(entries[-200:], indent=2), encoding="utf-8")
    return journal_path


def lister_fichiers_repertoire(dossier: Path) -> list[dict]:
    """Retourne l'état actuel des fichiers d'un répertoire (.solenia et .enc vus comme chiffrés)."""
    if not dossier.is_dir():
        return []
    resultat = []
    for item in sorted(dossier.rglob("*")):
        if item.is_file() and not _is_ignored_file(item):
            ext = get_encrypted_ext(item.name)
            statut = f"Chiffré ({ext})" if ext else "En clair"
            resultat.append(
                {
                    "nom": item.name,
                    "chemin": str(item),
                    "statut": statut,
                    "taille": item.stat().st_size,
                }
            )
    return resultat


# ---------------------------------------------------------------------------
# Analyse de l'état d'une cible (déjà chiffrée ? en clair ?)
# ---------------------------------------------------------------------------
def analyser_cible(target: Path | str, is_dir: Optional[bool] = None) -> tuple[int, int]:
    """
    Retourne (nb_fichiers_chiffres, nb_fichiers_en_clair) pour un fichier ou un répertoire.
    Les fichiers ignorés (cachés, .tmp, ...) ne sont pas comptés.
    """
    p = Path(target)
    if not p.exists():
        raise FileNotFoundError(f"Cible introuvable : {target}")
    dir_mode = p.is_dir() if is_dir is None else is_dir

    if not dir_mode:
        if _is_encrypted_file(p):
            return 1, 0
        return (0, 0) if _is_ignored_file(p) else (0, 1)

    nb_enc = 0
    nb_clair = 0
    for item in p.rglob("*"):
        if not item.is_file():
            continue
        if _is_encrypted_file(item):
            nb_enc += 1
        elif not _is_ignored_file(item):
            nb_clair += 1
    return nb_enc, nb_clair


def _fichiers_chiffres(p: Path, dir_mode: bool) -> list[Path]:
    if dir_mode:
        return [f for f in sorted(p.rglob("*")) if f.is_file() and _is_encrypted_file(f)]
    return [p] if p.is_file() and _is_encrypted_file(p) else []


def verifier_mot_de_passe_chiffrement(
    target: Path | str, mot_de_passe: str, is_dir: Optional[bool] = None
) -> bool:
    """Vérifie qu'un mot de passe ouvre bien (le premier) fichier chiffré de la cible."""
    p = Path(target)
    if not p.exists():
        raise FileNotFoundError(f"Cible introuvable : {target}")
    dir_mode = p.is_dir() if is_dir is None else is_dir
    fichiers = _fichiers_chiffres(p, dir_mode)
    if not fichiers:
        return True
    payload = json.loads(fichiers[0].read_text(encoding="utf-8"))
    try:
        dechiffrer_octets(payload, mot_de_passe, payload.get("algo"))
        return True
    except InvalidTag:
        return False


def changer_mot_de_passe_chiffrement(
    target: Path | str,
    ancien_mdp: str,
    nouveau_mdp: str,
    algo: AlgoName,
    is_dir: Optional[bool] = None,
    cancel_event: threading.Event | None = None,
) -> int:
    """
    Réinitialise le chiffrement : déchiffre chaque fichier avec l'ANCIEN mot de passe
    puis le rechiffre avec le NOUVEAU (et l'algorithme choisi).

    Opération « tout ou rien » : les fichiers sont d'abord préparés sous forme temporaire ;
    si un seul échoue (ancien mot de passe faux, fichier altéré...), AUCUN fichier n'est modifié.
    """
    p = Path(target)
    if not p.exists():
        raise FileNotFoundError(f"Cible introuvable : {target}")
    dir_mode = p.is_dir() if is_dir is None else is_dir
    fichiers = _fichiers_chiffres(p, dir_mode)
    if not fichiers:
        return 0

    temporaires: list[tuple[Path, Path]] = []
    try:
        for f in fichiers:
            if cancel_event and cancel_event.is_set():
                raise OperationCancelled("Opération annulée par l'utilisateur.")
            payload = json.loads(f.read_text(encoding="utf-8"))
            algo_f = payload.get("algo")
            if algo_f not in ("aes-gcm", "chacha20"):
                raise ValueError(f"Fichier '{f.name}' : algorithme inconnu ({algo_f}).")
            try:
                clair = dechiffrer_octets(payload, ancien_mdp, algo_f)
            except InvalidTag:
                raise ValueError(
                    f"Ancien mot de passe incorrect (ou fichier '{f.name}' altéré). "
                    f"Aucun fichier n'a été modifié."
                ) from None
            blob = chiffrer_octets(clair, nouveau_mdp, algo)
            tmp = f.with_name(f.name + ".rekey.tmp")
            tmp.write_text(json.dumps(blob), encoding="utf-8")
            temporaires.append((tmp, f))

        for tmp, f in temporaires:
            os.replace(tmp, f)
    except BaseException:
        for tmp, _ in temporaires:
            tmp.unlink(missing_ok=True)
        raise

    dossier_journal = p if dir_mode else p.parent
    enregistrer_journal(
        dossier_journal,
        "changement_mot_de_passe_chiffrement",
        {"fichiers": len(fichiers), "algo": algo},
    )
    return len(fichiers)


def chiffrer_fichier(
    fichier: Path,
    mot_de_passe: str,
    algo: AlgoName,
    supprimer_original: bool = True,
    cancel_event: threading.Event | None = None,
    extension: str = DEFAULT_ENCRYPTED_EXT,
) -> Path:
    if cancel_event and cancel_event.is_set():
        raise OperationCancelled("Opération annulée par l'utilisateur.")
    if not fichier.is_file() or _is_encrypted_file(fichier) or _is_ignored_file(fichier):
        raise ValueError("Fichier invalide, déjà chiffré (.solenia/.enc) ou ignoré.")

    ext = extension if extension in ENCRYPTED_EXTS else DEFAULT_ENCRYPTED_EXT
    blob = chiffrer_octets(fichier.read_bytes(), mot_de_passe, algo)
    cible = fichier.with_name(fichier.name + ext)
    cible.write_text(json.dumps(blob), encoding="utf-8")

    if cancel_event and cancel_event.is_set():
        cible.unlink(missing_ok=True)
        raise OperationCancelled("Opération annulée avant suppression de l'original.")

    if supprimer_original:
        fichier.unlink()
    return cible


def dechiffrer_fichier(
    fichier_enc: Path,
    mot_de_passe: str,
    algo: AlgoName,
    supprimer_enc: bool = True,
    cancel_event: threading.Event | None = None,
) -> Path:
    if cancel_event and cancel_event.is_set():
        raise OperationCancelled("Opération annulée par l'utilisateur.")
    ext = get_encrypted_ext(fichier_enc.name)
    if not fichier_enc.is_file() or not ext:
        raise ValueError("Fichier chiffré (.solenia ou .enc) invalide.")

    payload = json.loads(fichier_enc.read_text(encoding="utf-8"))
    clair = dechiffrer_octets(payload, mot_de_passe, algo)
    original = fichier_enc.with_name(fichier_enc.name[: -len(ext)])
    original.write_bytes(clair)

    if cancel_event and cancel_event.is_set():
        original.unlink(missing_ok=True)
        raise OperationCancelled("Opération annulée avant suppression du fichier chiffré.")

    if supprimer_enc:
        fichier_enc.unlink()
    return original


def verrouiller_repertoire(
    dossier: Path,
    mot_de_passe: str,
    algo: AlgoName,
    supprimer_originaux: bool = True,
    cancel_event: threading.Event | None = None,
    on_progress: Callable[[str, str], None] | None = None,
    extension: str = DEFAULT_ENCRYPTED_EXT,
) -> int:
    if not dossier.is_dir():
        raise ValueError("Répertoire invalide.")
    ext = extension if extension in ENCRYPTED_EXTS else DEFAULT_ENCRYPTED_EXT
    compteur = 0
    for item in sorted(dossier.rglob("*")):
        if cancel_event and cancel_event.is_set():
            raise OperationCancelled(f"Arrêté après {compteur} fichier(s) chiffré(s).")
        if item.is_file() and not _is_encrypted_file(item) and not _is_ignored_file(item):
            if on_progress:
                on_progress(item.name, "En cours de chiffrement...")
            chiffrer_fichier(
                item,
                mot_de_passe,
                algo,
                supprimer_original=supprimer_originaux,
                cancel_event=cancel_event,
                extension=ext,
            )
            compteur += 1
            if on_progress:
                on_progress(item.name + ext, f"Chiffré ({ext})")
    enregistrer_journal(
        dossier,
        "verrouiller_repertoire",
        {"chiffres": compteur, "algo": algo, "ext": ext},
    )
    return compteur


def deverrouiller_repertoire(
    dossier: Path,
    mot_de_passe: str,
    algo: AlgoName,
    supprimer_enc: bool = True,
    cancel_event: threading.Event | None = None,
    on_progress: Callable[[str, str], None] | None = None,
) -> tuple[int, int]:
    if not dossier.is_dir():
        raise ValueError("Répertoire invalide.")
    succes = 0
    echecs = 0
    fichiers_enc = [
        p for p in sorted(dossier.rglob("*")) if p.is_file() and _is_encrypted_file(p)
    ]
    for item_enc in fichiers_enc:
        if cancel_event and cancel_event.is_set():
            raise OperationCancelled(f"Arrêté après {succes} fichier(s) déchiffré(s).")
        if on_progress:
            on_progress(item_enc.name, "En cours de déchiffrement...")
        try:
            restored = dechiffrer_fichier(
                item_enc,
                mot_de_passe,
                algo,
                supprimer_enc=supprimer_enc,
                cancel_event=cancel_event,
            )
            succes += 1
            if on_progress:
                on_progress(restored.name, "Déchiffré")
        except OperationCancelled:
            raise
        except (InvalidTag, ValueError, json.JSONDecodeError):
            echecs += 1
            if on_progress:
                on_progress(item_enc.name, "Échec (mot de passe / algo)")
    enregistrer_journal(
        dossier,
        "deverrouiller_repertoire",
        {"dechiffres": succes, "echecs": echecs, "algo": algo, "exts": list(ENCRYPTED_EXTS)},
    )
    return succes, echecs


def _hash_mdp(mot_de_passe: str, salt: bytes) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return base64.b64encode(dk).decode("ascii")


def activer_authentification_repertoire(
    dossier: Path, mot_de_passe: str, algo: AlgoName
) -> dict:
    if not dossier.is_dir():
        raise ValueError("Répertoire invalide.")

    # Défense en profondeur : on ne peut pas (ré)définir la protection d'un répertoire
    # déjà protégé sans y être authentifié.
    if dossier_a_authentification(dossier) and not acces_autorise(dossier):
        raise PermissionError(
            "Ce répertoire est déjà protégé : authentifiez-vous d'abord pour modifier sa protection."
        )

    salt = os.urandom(16)
    recovery_key = os.urandom(24).hex()
    cle_chiffree_par_mdp = chiffrer_octets(recovery_key.encode("utf-8"), mot_de_passe, algo)
    mdp_chiffre_par_cle = chiffrer_octets(mot_de_passe.encode("utf-8"), recovery_key, algo)

    guard_data = {
        "version": 1,
        "target_dir": str(dossier.resolve()),
        "algo": algo,
        "salt": base64.b64encode(salt).decode("ascii"),
        "pwd_hash": _hash_mdp(mot_de_passe, salt),
        "locked": False,
        "failed_timestamps": [],
        "recovery_wrapped_with_pwd": cle_chiffree_par_mdp,
        "pwd_wrapped_with_recovery": mdp_chiffre_par_cle,
    }

    guard_path = obtenir_chemin_guard(dossier)
    guard_path.write_text(json.dumps(guard_data, indent=2), encoding="utf-8")

    desktop = Path.home() / "Desktop"
    desktop.mkdir(parents=True, exist_ok=True)
    desktop_key_path = desktop / f"cle_deblocage_{dossier.name}.key"

    key_bundle = {
        "dossier": str(dossier.resolve()),
        "algo": algo,
        "recovery_key": recovery_key,
        "pwd_wrapped_with_recovery": mdp_chiffre_par_cle,
        "usb_recommendation": (
            "IMPORTANT : Copiez ce fichier sur une clé USB externe et conservez-le en lieu sûr. "
            "Il permet de débloquer le répertoire après 5 échecs en 1 minute."
        ),
    }
    desktop_key_path.write_text(json.dumps(key_bundle, indent=2), encoding="utf-8")
    enregistrer_journal(
        dossier,
        "activer_authentification",
        {
            "algo": algo,
            "guard_path": str(guard_path),
            "key_desktop": str(desktop_key_path),
        },
    )

    # L'utilisateur vient de définir le mot de passe : sa session est ouverte.
    SESSIONS.ouvrir(dossier)

    return {
        "guard_path": guard_path,
        "desktop_key_path": desktop_key_path,
        "recovery_key": recovery_key,
    }


def verifier_acces_repertoire(dossier: Path, mot_de_passe: str) -> tuple[bool, str, bool]:
    """
    Vérifie le mot de passe d'accès au répertoire (5 échecs max en 1 minute).
    En cas de succès, ouvre la session de CE répertoire uniquement.
    Retourne : (acces_autorise, message, vient_de_se_bloquer)
    """
    guard_path = obtenir_chemin_guard(dossier)
    if not guard_path.exists():
        return True, "Aucune authentification active sur ce répertoire.", False

    data = json.loads(guard_path.read_text(encoding="utf-8"))
    if data.get("locked"):
        SESSIONS.fermer(dossier)
        return (
            False,
            "Répertoire BLOQUÉ suite à 5 échecs en 1 minute. Utilisez la clé de déblocage.",
            False,
        )

    salt = base64.b64decode(data["salt"])
    if _hash_mdp(mot_de_passe, salt) == data["pwd_hash"]:
        data["failed_timestamps"] = []
        guard_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        enregistrer_journal(dossier, "acces_autorise", {})
        SESSIONS.ouvrir(dossier)
        return True, "Authentification réussie. Accès au contenu du répertoire autorisé.", False

    # NB : time.time() (et non monotonic) car les horodatages sont persistés sur disque
    # et doivent rester valides après la fermeture / réouverture de l'application.
    now = time.time()
    recent = [
        ts for ts in data.get("failed_timestamps", []) if (now - ts) <= FAILED_WINDOW_SECONDS
    ]
    recent.append(now)
    data["failed_timestamps"] = recent

    nb_echecs = len(recent)
    restants = MAX_FAILED_ATTEMPTS - nb_echecs
    vient_de_bloquer = False

    if nb_echecs >= MAX_FAILED_ATTEMPTS:
        data["locked"] = True
        vient_de_bloquer = True
        SESSIONS.fermer(dossier)
        msg = (
            f"ALERTE : {MAX_FAILED_ATTEMPTS} échecs en 1 minute ! "
            f"Le répertoire est BLOQUÉ. Fournissez la clé de déblocage (dupliquée sur le Bureau ; à conserver sur USB)."
        )
        enregistrer_journal(dossier, "repertoire_bloque_5_echecs_1min", {})
    elif nb_echecs == 2:
        msg = (
            f"Mot de passe incorrect (2/{MAX_FAILED_ATTEMPTS} échecs en 1 minute) : "
            f"il reste {restants} essais avant blocage."
        )
        enregistrer_journal(
            dossier, "echec_authentification_avertissement_2", {"echecs_1min": nb_echecs}
        )
    else:
        msg = (
            f"Mot de passe incorrect ({nb_echecs}/{MAX_FAILED_ATTEMPTS} échecs en 1 minute ; "
            f"{restants} essai(s) restant(s) avant blocage)."
        )
        enregistrer_journal(dossier, "echec_authentification", {"echecs_1min": nb_echecs})

    guard_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return False, msg, vient_de_bloquer


def debloquer_repertoire_avec_cle(dossier: Path, chemin_cle: Path) -> tuple[bool, str]:
    guard_path = obtenir_chemin_guard(dossier)
    if not guard_path.exists():
        return False, "Aucun fichier de protection trouvé dans log/authentication pour ce répertoire."
    if not chemin_cle.is_file():
        return False, "Fichier de clé de déblocage introuvable."

    guard_data = json.loads(guard_path.read_text(encoding="utf-8"))
    key_bundle = json.loads(chemin_cle.read_text(encoding="utf-8"))

    algo: AlgoName = key_bundle.get("algo") or guard_data.get("algo")
    recovery_key = key_bundle.get("recovery_key", "")
    wrapped_pwd = key_bundle.get("pwd_wrapped_with_recovery") or guard_data.get(
        "pwd_wrapped_with_recovery"
    )

    if not recovery_key or not wrapped_pwd:
        return False, "Clé de déblocage invalide ou incomplète."

    try:
        mot_de_passe_retrouve = dechiffrer_octets(wrapped_pwd, recovery_key, algo).decode("utf-8")
        salt = base64.b64decode(guard_data["salt"])
        if _hash_mdp(mot_de_passe_retrouve, salt) != guard_data["pwd_hash"]:
            return False, "La clé ne correspond pas à la protection de ce répertoire."

        guard_data["locked"] = False
        guard_data["failed_timestamps"] = []
        guard_path.write_text(json.dumps(guard_data, indent=2), encoding="utf-8")
        enregistrer_journal(dossier, "debloque_par_cle", {})
        # La possession de la clé prouve l'identité : on ouvre la session de ce répertoire.
        SESSIONS.ouvrir(dossier)
        # Sécurité : le mot de passe retrouvé n'est volontairement plus affiché.
        return True, "Répertoire débloqué avec succès grâce à la clé. Session ouverte."
    except (InvalidTag, ValueError, Exception) as exc:
        return False, f"Échec du déchiffrement de la clé de déblocage : {exc}"


# --- Fonctions passerelles utilisées par app_gui.py ---
def encrypt_target(
    target: str,
    password: str,
    algo: AlgoName = "aes-gcm",
    is_dir: Optional[bool] = None,
    auto_encrypt: bool = False,
    extension: str = DEFAULT_ENCRYPTED_EXT,
) -> int:
    p = Path(target)
    if not p.exists():
        raise FileNotFoundError(f"Cible introuvable : {target}")
    dir_mode = p.is_dir() if is_dir is None else is_dir
    if not dir_mode:
        chiffrer_fichier(p, password, algo, supprimer_original=True, extension=extension)
        return 1
    return verrouiller_repertoire(
        p, password, algo, supprimer_originaux=True, extension=extension
    )


def encrypt_new_files_in_dir(
    target_dir: str,
    password: str,
    algo: AlgoName = "aes-gcm",
    extension: str = DEFAULT_ENCRYPTED_EXT,
) -> int:
    """Chiffre automatiquement chaque nouveau fichier en .solenia (par défaut) sans bloquer les suivants."""
    p = Path(target_dir)
    if not p.is_dir() or not password:
        return 0

    ext = extension if extension in ENCRYPTED_EXTS else DEFAULT_ENCRYPTED_EXT
    count = 0

    for item in sorted(p.rglob("*")):
        if not item.is_file() or _is_encrypted_file(item) or _is_ignored_file(item):
            continue
        try:
            s1 = item.stat().st_size
            time.sleep(0.15)
            if not item.exists():
                continue
            s2 = item.stat().st_size
            if s1 == s2:
                chiffrer_fichier(
                    item, password, algo, supprimer_original=True, extension=ext
                )
                count += 1
        except (PermissionError, FileNotFoundError, OSError):
            # Fichier encore ouvert par l'éditeur ou déjà traité : réessayé au cycle suivant
            continue

    if count > 0:
        enregistrer_journal(
            p,
            "auto_chiffrement_solenia",
            {"chiffres": count, "algo": algo, "ext": ext},
        )
    return count


def decrypt_target(
    target: str,
    password: str,
    algo: AlgoName = "aes-gcm",
    is_dir: Optional[bool] = None,
) -> int:
    p = Path(target)
    if not p.exists():
        raise FileNotFoundError(f"Cible introuvable : {target}")
    dir_mode = p.is_dir() if is_dir is None else is_dir
    if not dir_mode:
        dechiffrer_fichier(p, password, algo, supprimer_enc=True)
        return 1
    succes, echecs = deverrouiller_repertoire(p, password, algo, supprimer_enc=True)
    if succes == 0 and echecs > 0:
        raise ValueError(
            f"Échec du déchiffrement ({echecs} fichier(s) en échec) : vérifiez le mot de passe ou l'algorithme."
        )
    return succes