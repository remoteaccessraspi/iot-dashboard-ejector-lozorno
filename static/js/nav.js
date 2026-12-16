(function () {

  const handle = document.getElementById("navHandle");
  const links = document.getElementById("navLinks");

  if (!handle || !links || !document.body.classList.contains("hmi-theme")) {
    return;
  }

  const EDGE_PX = 6;

  function setOpen(open) {
    document.body.classList.toggle("nav-open", open);
    handle.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function isOpen() {
    return document.body.classList.contains("nav-open");
  }

  handle.addEventListener("click", () => setOpen(!isOpen()));

  document.addEventListener("pointermove", (event) => {
    if (event.pointerType === "mouse" && event.clientX <= EDGE_PX && !isOpen()) {
      setOpen(true);
    }
  });

  links.addEventListener("pointerleave", (event) => {
    if (event.pointerType === "mouse") {
      setOpen(false);
    }
  });

  document.addEventListener("pointerdown", (event) => {
    if (isOpen() && !links.contains(event.target) && !handle.contains(event.target)) {
      setOpen(false);
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !isOpen()) {
      return;
    }

    const active = document.activeElement;
    const restoreFocus = active === document.body || links.contains(active);
    setOpen(false);
    if (restoreFocus) {
      handle.focus({ preventScroll: true });
    }
  });

})();
