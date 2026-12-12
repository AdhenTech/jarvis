; Skrip Inno Setup untuk installer JARVIS. Dikompilasi otomatis oleh rilis.py.
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "dist\JARVIS"
#endif

[Setup]
AppId={{8F3C2A51-6B7E-4D2A-9C1F-4A7B5E2D9C10}
AppName=J.A.R.V.I.S.
AppVersion={#MyAppVersion}
AppVerName=J.A.R.V.I.S. {#MyAppVersion}
AppPublisher=JARVIS Pribadi
; Dipasang per-pengguna (tanpa hak admin), sehingga update otomatis bisa berjalan diam-diam tanpa jendela UAC.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\JARVIS
DisableProgramGroupPage=yes
DisableDirPage=auto
OutputDir=dist_installer
OutputBaseFilename=JARVIS-Setup-{#MyAppVersion}
SetupIconFile=aset\jarvis.ico
UninstallDisplayIcon={app}\JARVIS.exe
UninstallDisplayName=J.A.R.V.I.S. - Asisten AI Pribadi
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
english.WelcomeLabel2=Ini akan memasang [name/ver] di komputer Anda.%n%nJARVIS adalah asisten AI suara dengan tampilan hologram. Update baru akan dipasang otomatis.
english.FinishedLabel=JARVIS sudah terpasang. Ucapkan "Jarvis" untuk memanggilnya.

[Tasks]
Name: "desktopicon"; Description: "Buat ikon di Desktop"; GroupDescription: "Pintasan:"
Name: "autostart"; Description: "Jalankan JARVIS otomatis saat Windows menyala"; GroupDescription: "Lainnya:"

[InstallDelete]
; Bersihkan file versi lama sebelum memasang versi baru
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\JARVIS"; Filename: "{app}\JARVIS.exe"
Name: "{autodesktop}\JARVIS"; Filename: "{app}\JARVIS.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "JARVIS"; ValueData: """{app}\JARVIS.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
; Juga berjalan saat update diam-diam, sehingga JARVIS otomatis terbuka lagi setelah diperbarui.
Filename: "{app}\JARVIS.exe"; Description: "Jalankan JARVIS sekarang"; Flags: nowait postinstall; Check: BolehJalankan

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im JARVIS.exe"; Flags: runhidden; RunOnceId: "TutupJarvis"

[Code]
// Parameter /NOLAUNCH dipakai saat pengujian agar JARVIS tidak langsung dibuka.
function BolehJalankan: Boolean;
var
  i: Integer;
begin
  Result := True;
  for i := 1 to ParamCount do
    if CompareText(ParamStr(i), '/NOLAUNCH') = 0 then
      Result := False;
end;
