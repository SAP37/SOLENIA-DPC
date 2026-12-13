# 🔐 SOLENIA – DataProtection (Coffre-Fort Cryptographique)

Application de bureau Windows pour **chiffrer et déchiffrer des fichiers et des répertoires** avec un mot de passe, une **authentification par répertoire** et un **tableau de bord** de suivi. Interface moderne en Python (CustomTkinter), cryptographie basée sur la bibliothèque `cryptography`.

> « Garde ton cœur plus que toute autre chose, car de lui viennent les sources de la vie. » — Proverbes 4:23

---

## ✨ Fonctionnalités

### Chiffrement
- Chiffrement d'un **fichier unique** ou d'un **répertoire complet** (récursif).
- Deux algorithmes authentifiés au choix : **AES-256-GCM** et **ChaCha20-Poly1305**.
- Dérivation de clé **PBKDF2-HMAC-SHA256** (600 000 itérations, sel aléatoire par fichier).
- Fichiers chiffrés au format `.solenia` (les anciens `.enc` restent supportés).
- **Chiffrement automatique** des nouveaux fichiers déposés dans un répertoire surveillé.
- **Détection d'un chiffrement existant** : si la cible est déjà chiffrée, l'application demande l'ancien mot de passe, déchiffre puis rechiffre avec le nouveau. L'opération est « tout ou rien » : si l'ancien mot de passe est faux, aucun fichier n'est modifié.
- Fenêtres de confirmation avant toute opération destructive (suppression des originaux).

### Authentification par répertoire
- Protection d'accès **indépendante pour chaque répertoire**.
- Authentification **une seule fois** : la session reste ouverte jusqu'à l'expiration d'inactivité (1 à 30 min, réglable) ou la fermeture de l'application.
- Boutons *Chiffrer / Déchiffrer / Modifier l'authentification* **grisés** tant qu'un répertoire protégé n'est pas authentifié.
- **Blocage automatique après 5 échecs en 1 minute**, avec déblocage par une **clé de récupération `.key`** (copiée sur le Bureau, à conserver sur une clé USB).
- Journal d'événements par répertoire (accès, échecs, blocages, opérations).

### Tableau de bord
- Indicateurs : répertoires et fichiers chiffrés / déchiffrés.
- Graphiques mensuels et totaux.
- Liste des répertoires protégés : **clic pour sélectionner** la cible directement depuis le tableau.
- Les chemins supprimés, déplacés ou renommés sont signalés en rouge (« Introuvable ») et peuvent être retirés de la liste.
- Colonne d'état d'accès : *Protégé / Ouvert / Bloqué*.

### Interface
- 4 thèmes : Blanc, Noir, Bleu-Violet, Dégradé Bas → Haut.
- Opérations exécutées en arrière-plan (interface non bloquée), avec verrou **par répertoire**.

---

## 🧱 Structure du projet

```
Coffre/
├── app_gui.py            # Interface graphique (CustomTkinter)
├── crypto_core.py        # Cryptographie, authentification, sessions, journaux
├── telemetry_store.py    # Statistiques du tableau de bord
├── installer.iss         # Script Inno Setup (installateur Windows)
├── build_installer.ps1   # Build : PyInstaller + Inno Setup
├── assets/               # (optionnel) image de fond bg_solenia.png/jpg
└── .vscode/tasks.json    # Tâche de build (Ctrl+Shift+B)
--- .venv/
```

---

## 🚀 Installation et lancement (développement)

**Prérequis :** Windows 10/11, Python 3.11 ou supérieur.

```powershell
git clone https://github.com/<votre-compte>/<votre-depot>.git
cd <votre-depot>

python -m venv .venv
.\.venv\Scripts\activate

pip install customtkinter cryptography matplotlib pillow
python app_gui.py
```

---

## 📦 Générer l'exécutable et l'installateur

Prérequis supplémentaires : `pip install pyinstaller` et [Inno Setup](https://jrsoftware.org/isinfo.php).

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build_installer.ps1
```

Dans Visual Studio Code, la même opération est disponible avec **Ctrl+Shift+B**.

Résultat :
- `dist\CoffreFort.exe` : exécutable autonome
- `release\Setup_CoffreFort_v1.0.0.exe` : installateur Windows

---

## 🔑 Utilisation rapide

1. Choisissez la **cible** (répertoire ou fichier) via *Parcourir* ou en cliquant une ligne du tableau de bord.
2. Choisissez l'**algorithme** et saisissez le **mot de passe de chiffrement**.
3. Cliquez sur **Chiffrer / Verrouiller** et confirmez.
4. (Optionnel) Cliquez sur **Activer l'authentification** pour protéger l'accès au répertoire : une clé de récupération `.key` est créée sur le Bureau.
5. Pour récupérer vos fichiers : **Déchiffrer / Déverrouiller** avec le même mot de passe.

---

## 🛡️ Sécurité – à lire

- **Sans le mot de passe de chiffrement, les données sont irrécupérables.** Il n'existe aucune porte dérobée.
- Les fichiers originaux sont **supprimés** après chiffrement : faites une sauvegarde avant les premiers essais.
- Le fichier `.key` de récupération permet de débloquer un répertoire : **conservez-le hors du PC** (clé USB) et ne le partagez jamais.
- L'authentification par répertoire protège l'accès **via l'application**. Elle ne remplace pas le chiffrement : seul un répertoire chiffré est protégé contre une lecture directe des fichiers.
- Les sessions ouvertes ne sont jamais écrites sur disque : redémarrer l'application impose une nouvelle authentification.
- Ce projet est à vocation **pédagogique** et n'a pas fait l'objet d'un audit de sécurité indépendant.

---

## 🧰 Technologies

Python · CustomTkinter · cryptography (AES-GCM, ChaCha20-Poly1305, PBKDF2) · Matplotlib · Pillow · PyInstaller · Inno Setup

---

## 🗺️ Pistes d'évolution

- Barre de progression et annulation des opérations longues
- Chiffrement en flux pour les très gros fichiers
- Export / import des journaux
- Version multiplateforme (Linux / macOS)

---

## 📄 Licence

À définir (par exemple MIT). Ajoutez un fichier `LICENSE` à la racine du dépôt.

## 👤 Auteur

Projet SOLENIA – DataProtection.
