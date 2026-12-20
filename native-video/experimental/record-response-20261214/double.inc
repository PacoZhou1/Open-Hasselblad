            if (touchVot.videoMode && touchVot.navigationContext === "viewfinder" &&
                    root.viewModel.screenBack && !root.viewModel.swipingControlScreen &&
                    !isPinching && !root.viewModel.isZoomed && touchVot.identificationBlocksDouble) {
                // Never alter an OEM preference, the AF target or the ML graph.
                touchVot.controlEvent("tracking_hint", {reason:"detection"});
                return;
            }
