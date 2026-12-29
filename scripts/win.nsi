; Windows のインストーラー。scripts/win.py が、HAN (版)・DE (できた物の場所) を渡して呼ぶ。
; 使う人ごとに入れる (管理者の権限は要らない)。置き場は %LOCALAPPDATA%\Programs\GoalDesk に決めてある。
; 会話やゴールのデータは %LOCALAPPDATA%\GoalDesk にあり、入れ直しても、アンインストールしても消えない。
; GoalDesk-setup.exe /S で、画面を出さずに入れる。止められない物があれば、何も変えずに終了コード 1 で終わる。
; -DKENSA=<フォルダ> で、本物の置き場・スタートメニュー・登録を使わない、検査用のインストーラーになる。
!ifdef KENSA
  !define OKI "${KENSA}\Programs\GoalDesk"
  !define MENYUU "${KENSA}"
  !define TOUROKU "Software\GoalDesk_kensa"
  SetCompress off
!else
  !define OKI "$LOCALAPPDATA\Programs\GoalDesk"
  !define MENYUU "$SMPROGRAMS"
  !define TOUROKU "Software"
  SetCompressor /SOLID lzma
!endif
!ifndef SERVER
  !define SERVER "..\server"
!endif
!ifndef AKAUNTO
  !define AKAUNTO "..\accounts\target\release\goaldesk-accounts.exe"
!endif
Unicode true
RequestExecutionLevel user
Name "GoalDesk"
OutFile "${DE}"
InstallDir "${OKI}"
BrandingText "GoalDesk ${HAN}"
ShowInstDetails nevershow
ShowUninstDetails nevershow
VIProductVersion "${HAN}.0"
VIAddVersionKey /LANG=1041 "ProductName" "GoalDesk"
VIAddVersionKey /LANG=1041 "FileDescription" "GoalDesk のインストーラー"
VIAddVersionKey /LANG=1041 "FileVersion" "${HAN}"
VIAddVersionKey /LANG=1041 "LegalCopyright" " "

!include "MUI2.nsh"
!define MUI_ICON "..\icon\goaldesk.ico"
!define MUI_UNICON "..\icon\goaldesk.ico"
!define MUI_FINISHPAGE_TITLE "GoalDesk を入れた"
!define MUI_FINISHPAGE_TEXT "スタートメニューの GoalDesk からも開ける。"
!define MUI_FINISHPAGE_RUN "$INSTDIR\GoalDesk.exe"
!define MUI_FINISHPAGE_RUN_TEXT "GoalDesk を開く"
!define MUI_UNCONFIRMPAGE_TEXT_TOP "GoalDesk を、この PC から外す。会話やゴールのデータは消さずに、$LOCALAPPDATA\GoalDesk に残す。"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Japanese"

!define KESU "${TOUROKU}\Microsoft\Windows\CurrentVersion\Uninstall\GoalDesk"
!define RINKU "${TOUROKU}\Classes\goaldesk"

; ウィンドウとサーバーを止める。止められなければ、GoalDesk.exe が理由を出して 1 を返すので、何も変えずに終わる。/S のときは、出さずに kidou.log に書く。
; GoalDesk.exe そのものが壊れていて起動しないときは 1 にならず、先へ進む。前に入れる途中で止まっても、入れ直すか外すことができる
!macro TOMERU
  ${If} ${FileExists} "$INSTDIR\GoalDesk.exe"
    StrCpy $1 ""
    ${If} ${Silent}
      StrCpy $1 " --damaru"
    ${EndIf}
    ExecWait '"$INSTDIR\GoalDesk.exe" --tomeru$1' $0
    ${If} $0 == 1
      SetErrorLevel 1
      Quit
    ${EndIf}
  ${EndIf}
!macroend

!macro OKENAI
  ${If} ${Errors}
    MessageBox MB_ICONSTOP "ファイルを置けなかった。GoalDesk を閉じてから、もう一度入れる。" /SD IDOK
    SetErrorLevel 1
    Quit
  ${EndIf}
!macroend

Function .onInit
  StrCpy $INSTDIR "${OKI}" ; /D= で、ほかの場所を指しても使わない。python・server・mae のフォルダを消すので
FunctionEnd

Section "GoalDesk"
  !insertmacro TOMERU
  SetOutPath "$INSTDIR"
  ClearErrors
  File "..\target\release\GoalDesk.exe" ; いちばん先に置く。まだ動いていて置けなければ、ほかの物を変えずに終わる
  !insertmacro OKENAI
  ; 前の版を mae へ動かしてから置く。アカウントの部品は、サーバーが止まってからも、仕事を済ませるまで最長 60 秒動く。AI が打ったコマンドの Python も、動いていることがある。動いている物は、上書きも削除もできないが、フォルダごと動かすことはできる。mae に残った物は、次に入れるときに消える
  RMDir /r "$INSTDIR\mae"
  StrCpy $2 1
  ${While} ${FileExists} "$INSTDIR\mae\$2\*.*"
    IntOp $2 $2 + 1
  ${EndWhile}
  CreateDirectory "$INSTDIR\mae\$2"
  Rename "$INSTDIR\python" "$INSTDIR\mae\$2\python"
  Rename "$INSTDIR\server" "$INSTDIR\mae\$2\server"
  Rename "$INSTDIR\goaldesk-accounts.exe" "$INSTDIR\mae\$2\goaldesk-accounts.exe"
  Delete "$INSTDIR\server\_ichiran.json" ; server を動かせなかったとき。これが残っていると、このあと途中で止まったときに、GoalDesk.exe が「入っている」と見て、書きかけの Python で止めようとする
  ClearErrors
  File "${AKAUNTO}"
  File /oname=LICENSE-accounts.txt "..\accounts\LICENSE"
  File /r "..\dekita\win\python"
  File /r /x __pycache__ /x data "${SERVER}"
  !insertmacro OKENAI
  RMDir /r "$INSTDIR\mae"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "${MENYUU}\GoalDesk.lnk" "$INSTDIR\GoalDesk.exe"
  ; 通知を押したときに開くリンク (goaldesk:会話の番号)
  WriteRegStr HKCU "${RINKU}" "" "URL:GoalDesk"
  WriteRegStr HKCU "${RINKU}" "URL Protocol" ""
  WriteRegStr HKCU "${RINKU}\shell\open\command" "" '"$INSTDIR\GoalDesk.exe" "%1"'
  WriteRegStr HKCU "${KESU}" "DisplayName" "GoalDesk"
  WriteRegStr HKCU "${KESU}" "DisplayVersion" "${HAN}"
  WriteRegStr HKCU "${KESU}" "DisplayIcon" "$INSTDIR\GoalDesk.exe"
  WriteRegStr HKCU "${KESU}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KESU}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${KESU}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${KESU}" "EstimatedSize" ${KB}
  WriteRegDWORD HKCU "${KESU}" "NoModify" 1
  WriteRegDWORD HKCU "${KESU}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  !insertmacro TOMERU
  Delete "$INSTDIR\GoalDesk.exe"
  ${ForEach} $2 1 65 + 1 ; 動いている部品が、仕事を済ませて終わるのを待つ
    RMDir /r "$INSTDIR\python"
    RMDir /r "$INSTDIR\server"
    RMDir /r "$INSTDIR\mae"
    Delete "$INSTDIR\goaldesk-accounts.exe"
    ${IfNot} ${FileExists} "$INSTDIR\python\*.*"
    ${AndIfNot} ${FileExists} "$INSTDIR\mae\*.*"
    ${AndIfNot} ${FileExists} "$INSTDIR\goaldesk-accounts.exe"
      ${ExitFor}
    ${EndIf}
    Sleep 1000
  ${Next}
  Delete "$INSTDIR\LICENSE-accounts.txt"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "${MENYUU}\GoalDesk.lnk"
  DeleteRegKey HKCU "${RINKU}"
  DeleteRegKey HKCU "${TOUROKU}\Classes\AppUserModelId\GoalDesk.Tsuchi"
  DeleteRegKey HKCU "${KESU}"
SectionEnd
