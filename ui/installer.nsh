# What our installer adds to electron-builder's own, which already installs over the old version, in
# the folder it was in. It says what it is about to do, and asks before going back to an older
# version. There is room for about 55 letters. Settings are in %APPDATA%\Astrella (or
# Astrella Dev), which neither it nor the uninstaller touches.

!include WordFunc.nsh

!macro customHeader
  # electron-builder leaves these two out once there is a customCheckAppRunning
  !include "getProcessInfo.nsh"
  Var pid
!macroend

!macro customInit
  ReadRegStr $R0 SHELL_CONTEXT "${UNINSTALL_REGISTRY_KEY}" DisplayVersion
  ${if} $R0 != ""
  ${andIf} "${PRODUCT_NAME}" == "Astrella"       # any dev build may replace another
    ${VersionCompare} "$R0" "${VERSION}" $R1
    ${if} $R1 == 1
      MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "${PRODUCT_NAME} $R0 is installed, which is newer than ${VERSION}.$\r$\n$\r$\nGo back to ${VERSION}? Your settings are kept." /SD IDYES IDYES +2
      Quit
    ${endIf}
  ${endIf}
!macroend

# The updater keeps a copy of the installer, to download only what changed next time
!macro customUnInstall
  ${ifNot} ${isUpdated}
    RMDir /r "$LOCALAPPDATA\${APP_PACKAGE_NAME}-updater"
  ${endIf}
!macroend

# The first thing it does once its window is up
!macro customCheckAppRunning
  !ifndef BUILD_UNINSTALLER
    ${ifNot} ${Silent}
      ReadRegStr $R0 SHELL_CONTEXT "${UNINSTALL_REGISTRY_KEY}" DisplayVersion
      ${if} $R0 == ""
        StrCpy $R1 "Installing ${PRODUCT_NAME} ${VERSION}..."
      ${elseif} $R0 == "${VERSION}"
        StrCpy $R1 "Installing ${VERSION} again. Your settings are kept."
      ${else}
        StrCpy $R1 "Updating $R0 to ${VERSION}. Your settings are kept."
        ${VersionCompare} "$R0" "${VERSION}" $R2
        ${if} $R2 == 1
          StrCpy $R1 "Replacing $R0 with ${VERSION}. Your settings are kept."
        ${endIf}
      ${endIf}
      FindWindow $0 "#32770" "" $HWNDPARENT
      FindWindow $0 "#32770" "" $HWNDPARENT $0
      GetDlgItem $0 $0 1000
      SendMessage $0 ${WM_SETTEXT} 0 "STR:$R1"
    ${endIf}
  !endif
  !insertmacro IS_POWERSHELL_AVAILABLE
  !insertmacro _CHECK_APP_RUNNING
!macroend
