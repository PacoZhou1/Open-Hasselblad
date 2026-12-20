        // HblTouchArea emits clicked on release 1, then doubleClicked
        // *instead of* clicked on release 2. Preserve the first seed and
        // its receipt, even if it has not yet left the Qt event queue.
        function acceptVideoDouble(pt: point) : bool {
            if (!touchVot.canPreview) return false;
            if (!root.viewModel.screenBack || root.viewModel.swipingControlScreen || isPinching)
                return true;
            if (votSingleTap.running || touchVot.ownsInput) {
                if (!votSingleTap.running) touchVot.previewPending = false;
                return true;
            }
            // A first press could arrive before the backend becomes ready.
            if (touchVot.canRoute) handleOnClicked(pt);
            else touchVot.clearPressFeedbackIfIdle("double_unavailable");
            return true;
        }
