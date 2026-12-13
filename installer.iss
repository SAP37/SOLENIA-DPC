[Setup]
AppName=Coffre-Fort Cryptographique
AppVersion=1.0.0
DefaultDirName={autopf}\CoffreFort
DefaultGroupName=Coffre-Fort Cryptographique
OutputDir=release
OutputBaseFilename=Setup_CoffreFort_v1.0.0
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\CoffreFort.exe

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le &Bureau"; GroupDescription: "Raccourcis supplémentaires :"; Flags: unchecked
Name: "prereq_python"; Description: "Télécharger et installer &Python 3.13 (prérequis optionnel)"; GroupDescription: "Prérequis recommandés :"; Flags: unchecked
Name: "prereq_virtualbox"; Description: "Télécharger et installer Oracle &VirtualBox (prérequis optionnel)"; GroupDescription: "Prérequis recommandés :"; Flags: unchecked

[Files]
Source: "dist\CoffreFort.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Coffre-Fort Cryptographique"; Filename: "{app}\CoffreFort.exe"
Name: "{autodesktop}\Coffre-Fort Cryptographique"; Filename: "{app}\CoffreFort.exe"; Tasks: desktopicon

[Run]
Filename: "{tmp}\python-installer.exe"; Parameters: "/passive InstallAllUsers=1 PrependPath=1"; StatusMsg: "Installation de Python..."; Check: ShouldInstallPython; Flags: waituntilterminated skipifdoesntexist
Filename: "{tmp}\VirtualBox-installer.exe"; Parameters: "--silent"; StatusMsg: "Installation d'Oracle VirtualBox..."; Check: ShouldInstallVBox; Flags: waituntilterminated skipifdoesntexist
Filename: "{app}\CoffreFort.exe"; Description: "Lancer Coffre-Fort Cryptographique"; Flags: nowait postinstall skipifsilent

[Code]
var
  DownloadPage: TDownloadWizardPage;
  PythonDownloaded: Boolean;
  VBoxDownloaded: Boolean;

function OnDownloadProgress(const Url, FileName: string; const Progress, ProgressMax: Int64): Boolean;
begin
  Result := True;
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage(
    'Téléchargement des prérequis',
    'Téléchargement des composants sélectionnés (Python / VirtualBox)...',
    @OnDownloadProgress
  );
end;

function ShouldInstallPython: Boolean;
begin
  Result := WizardIsTaskSelected('prereq_python') and PythonDownloaded;
end;

function ShouldInstallVBox: Boolean;
begin
  Result := WizardIsTaskSelected('prereq_virtualbox') and VBoxDownloaded;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpSelectTasks then
  begin
    PythonDownloaded := False;
    VBoxDownloaded := False;
    DownloadPage.Clear;

    if WizardIsTaskSelected('prereq_python') then
    begin
      // Remplacez l'URL si nécessaire par la version Python souhaitée
      DownloadPage.Add(
        'https://www.python.org/ftp/python/3.13.1/python-3.13.1-amd64.exe',
        'python-installer.exe',
        ''
      );
    end;

    if WizardIsTaskSelected('prereq_virtualbox') then
    begin
      // Vérifiez la version courante sur virtualbox.org avant compilation finale
      DownloadPage.Add(
        'https://download.virtualbox.org/virtualbox/7.1.6/VirtualBox-7.1.6-167084-Win.exe',
        'VirtualBox-installer.exe',
        ''
      );
    end;

    if (WizardIsTaskSelected('prereq_python') or WizardIsTaskSelected('prereq_virtualbox')) then
    begin
      DownloadPage.Show;
      try
        try
          DownloadPage.Download;
          PythonDownloaded := WizardIsTaskSelected('prereq_python');
          VBoxDownloaded := WizardIsTaskSelected('prereq_virtualbox');
        except
          SuppressibleMsgBox(
            'Le téléchargement d''un prérequis a échoué (vérifiez votre connexion internet). L''installation de Coffre-Fort continue sans ce prérequis.',
            mbError,
            MB_OK,
            IDOK
          );
        end;
      finally
        DownloadPage.Hide;
      end;
    end;
  end;
end;