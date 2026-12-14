; Ajouts d'AMINA IA à l'installateur produit par Tauri.
;
; Le moteur embarqué (amina-runtime) compte plus de 2 000 fichiers et change à chaque version : l'ancien est retiré en
; entier avant de copier le nouveau, pour ne jamais mélanger deux versions. Le dossier de l'utilisateur
; (%USERPROFILE%\AMINA IA : projets, vidéos, modèles, programmes téléchargés) n'est jamais modifié ici.

!macro NSIS_HOOK_PREINSTALL
  !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  ; Windows met un instant à libérer les fichiers du moteur que l'application vient d'arrêter.
  Sleep 800
  SetOutPath $TEMP
  ; Ce fichier n'existe que dans un moteur copié par cet installateur.
  ${If} ${FileExists} "$INSTDIR\amina-runtime\python\amina-runtime.json"
    RMDir /r "$INSTDIR\amina-runtime"
  ${EndIf}
  SetOutPath $INSTDIR
!macroend

!macro NSIS_HOOK_POSTINSTALL
  ; Après une installation silencieuse, le désinstallateur demanderait sinon la langue, en anglais.
  WriteRegStr "${MUI_LANGDLL_REGISTRY_ROOT}" "${MUI_LANGDLL_REGISTRY_KEY}" "${MUI_LANGDLL_REGISTRY_VALUENAME}" $LANGUAGE
!macroend

!macro NSIS_HOOK_POSTUNINSTALL
  ; Tauri a déjà supprimé chaque fichier copié : il reste ceux qu'un programme aurait ajoutés.
  RMDir /r "$INSTDIR\amina-runtime"
  RMDir "$INSTDIR"
  ${If} $UpdateMode <> 1
  ${AndIf} $PassiveMode <> 1
  ${AndIf} ${FileExists} "$PROFILE\AMINA IA\*.*"
    ${If} $LANGUAGE == 1036
      MessageBox MB_ICONINFORMATION|MB_OK "Vos projets, vos vidéos et les programmes téléchargés sont conservés dans :$\n$\n$PROFILE\AMINA IA$\n$\nSupprimez ce dossier vous-même si vous n'en avez plus besoin." /SD IDOK
    ${Else}
      MessageBox MB_ICONINFORMATION|MB_OK "Your projects, videos and downloaded programs are kept in:$\n$\n$PROFILE\AMINA IA$\n$\nDelete this folder yourself if you no longer need it." /SD IDOK
    ${EndIf}
  ${EndIf}
!macroend
