// Error page: "Go back" needs a script because the CSP forbids inline handlers. Hidden when there is nothing to go back to.
const b = document.getElementById("back");
if (b) { if (history.length > 1) b.addEventListener("click", () => history.back()); else b.hidden = true; }
