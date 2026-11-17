.pragma library
// The stock StateMachineViewModel owns exactly one custom-button handler.
// Signal arguments carry user intent, including a repeated native value.
function find(stock) {
    if (!stock || !stock.data) return null;
    var sm=null,n=Math.min(stock.data.length,128);
    for (var i=0;i<n;++i) {
        var candidate=stock.data[i];
        if (candidate && candidate.blockKeys!==undefined && typeof candidate.toggle_screen==="function") { sm=candidate;break; }
    }
    if (!sm || !sm.data) return null;
    var target=null,found=0;
    for (var j=0;j<sm.data.length;++j) {
        var child=sm.data[j];
        if (child && child.objectName==="CropModeHandler_root" && child.setArbitraryTracking) { target=child;found++; }
    }
    return found===1 && target && target.setArbitraryTracking.connect ? target : null;
}
