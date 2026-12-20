    // The stock main screen is the drawer's default state (""). Its
    // "main_menu" state is a loaded submenu with its own dialogs and keys.
    // Leave those, and any selector that has taken focus, to their owner.
    function returnFromVideoMenu() {
        var drawer = control_drawer_loader.item;
        var sm = stateMachineViewModel;
        var menu = mainViewModel.mainMenu;
        var control = mainViewModel.controlScreen;
        if ((root.state !== "main_menu" && root.state !== "control_screen") ||
                root.videoHandoffControlled || !drawer || !control_drawer_loader.visible ||
                !drawer.activeFocus || (drawer.state !== "" && drawer.state !== "control_screen") ||
                swipe_area.swiping || swipe_area.animatingSwipe || timeout_text_loader.active ||
                sm.blockKeys || sm.activeError || sm.exposing || !sm.allowTransparentState ||
                sm.systemState !== HblmTypes.E_SystemState_Active ||
                menu.preventSwipe || menu.keepStateOnExit || menu.factoryResetActive ||
                menu.resetImageSequenceActive || control.preventSwipe || control.popupActive)
            return false;
        // Same signal as the stock Live View shortcut; don't set a QML state
        // manually, clear a still guard, restart video or use the recorder mailbox.
        mainViewModel.setLiveView(true);
        return true;
    }
