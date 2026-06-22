(() => {
  const STORAGE_KEY = "tc_tutorial_seen";
  const STATE = {
    open: false,
    index: 0,
    launcher: null,
    overlay: null,
    panel: null,
    note: null,
    highlight: null,
    observer: null,
    timer: null,
    syncLocked: false,
    syncPending: false,
    currentPath: location.pathname,
  };

  const STEPS = [
    {
      title: "Bienvenida",
      body: "Esta guía te muestra dónde se cargan los equipos, el personal, los materiales, los gastos y los cobros para cada proyecto.",
      helper: "Empieza por entender la estructura general y luego entra a un proyecto para registrar movimientos.",
    },
    {
      title: "Dashboard",
      body: "Aquí ves ingresos, gastos, ganancia neta y el resumen mensual de la empresa.",
      targetText: ["Dashboard"],
      helper: "Sirve para revisar cómo va el negocio en conjunto.",
    },
    {
      title: "Proyectos",
      body: "Aquí creas cada obra o proyecto. Después entras al detalle para registrar combustible, mano de obra, materiales, gastos y cobros.",
      targetText: ["Proyectos", "Nuevo proyecto"],
      helper: "Primero creas el proyecto y luego llenas todos sus costos e ingresos.",
    },
    {
      title: "Catálogo",
      body: "En Catálogo registras tus equipos, tu personal y tus materiales reutilizables antes de asignarlos a un proyecto.",
      targetText: ["Catálogo"],
      helper: "Te evita volver a escribir los mismos datos cada vez.",
    },
    {
      title: "Detalle del proyecto",
      body: "Dentro de un proyecto tienes pestañas para Combustible, Mano de obra, Materiales, Gastos e Ingresos.",
      targetText: ["Combustible", "Mano de obra", "Materiales", "Gastos", "Ingresos"],
      helper: "Aquí registras lo que realmente cuesta y lo que cobras en cada obra.",
    },
    {
      title: "Reportes",
      body: "Aquí comparas ingresos contra gastos y puedes imprimir o sacar un PDF con el resumen.",
      targetText: ["Reportes", "Imprimir / PDF"],
      helper: "Es útil para entregar avances al cliente o revisar rentabilidad.",
    },
    {
      title: "Ajustes",
      body: "Desde Ajustes puedes cambiar el PIN, hacer backup y restaurar datos.",
      targetText: ["Ajustes"],
      helper: "Conviene usarlo para respaldos periódicos.",
    },
  ];

  function createEl(tag, attrs = {}, children = []) {
    const el = document.createElement(tag);
    Object.entries(attrs).forEach(([key, value]) => {
      if (value == null) return;
      if (key === "className") el.className = value;
      else if (key === "text") el.textContent = value;
      else if (key === "html") el.innerHTML = value;
      else if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2).toLowerCase(), value);
      else el.setAttribute(key, value);
    });
    children.forEach((child) => el.append(child));
    return el;
  }

  function allCandidates() {
    return Array.from(document.querySelectorAll("button, a, [role='button'], .tab, .nav-item, .btn"));
  }

  function textMatches(nodeText, target) {
    const normalizedNode = nodeText.replace(/\s+/g, " ").trim().toLowerCase();
    const normalizedTarget = target.replace(/\s+/g, " ").trim().toLowerCase();
    return normalizedNode === normalizedTarget || normalizedNode.includes(normalizedTarget);
  }

  function findTarget(step) {
    if (!step.targetText) return null;
    const targets = Array.isArray(step.targetText) ? step.targetText : [step.targetText];
    for (const target of targets) {
      const match = allCandidates().find((node) => textMatches(node.textContent || "", target));
      if (match) return match;
    }
    return null;
  }

  function clearHighlight() {
    if (STATE.highlight) {
      STATE.highlight.classList.remove("tc-tutorial-highlight");
      STATE.highlight = null;
    }
    if (STATE.note) {
      STATE.note.remove();
      STATE.note = null;
    }
  }

  function placeNote(target, title, body) {
    const note = createEl("div", { className: "tc-tutorial-floating-note" });
    note.append(
      createEl("strong", { text: title }),
      createEl("div", { text: body })
    );
    document.body.appendChild(note);

    const rect = target.getBoundingClientRect();
    const top = Math.max(12, Math.min(window.innerHeight - 140, rect.bottom + 12));
    const left = Math.max(12, Math.min(window.innerWidth - 340, rect.left));
    note.style.top = `${top}px`;
    note.style.left = `${left}px`;
    STATE.note = note;
  }

  function updateHighlight() {
    if (STATE.syncLocked) return;
    const step = STEPS[STATE.index];
    if (!STATE.open || !step) {
      clearHighlight();
      return;
    }

    const target = findTarget(step);
    if (!target) {
      clearHighlight();
      return;
    }

    if (STATE.highlight === target && STATE.note) return;

    STATE.syncLocked = true;
    clearHighlight();
    STATE.highlight = target;
    target.classList.add("tc-tutorial-highlight");
    target.scrollIntoView({ behavior: "smooth", block: "center", inline: "center" });
    placeNote(target, step.title, step.helper);
    window.requestAnimationFrame(() => {
      STATE.syncLocked = false;
      if (STATE.syncPending) {
        STATE.syncPending = false;
        updateHighlight();
      }
    });
  }

  function setOpen(value) {
    STATE.open = value;
    if (STATE.overlay) STATE.overlay.dataset.open = String(value);
    if (STATE.panel) STATE.panel.dataset.open = String(value);
    if (STATE.launcher) STATE.launcher.textContent = value ? "Cerrar guía" : "Tutorial";
    if (value) {
      document.body.style.overflow = "hidden";
      updatePanel();
      updateHighlight();
    } else {
      document.body.style.overflow = "";
      clearHighlight();
    }
  }

  function renderPanel() {
    if (STATE.panel) STATE.panel.remove();
    const step = STEPS[STATE.index];
    const panel = createEl("div", { id: "tc-tutorial-panel" });
    panel.append(
      createEl("div", { className: "tc-tutorial-meta" }, [
        createEl("span", { text: `Paso ${STATE.index + 1} de ${STEPS.length}` }),
        createEl("span", { text: step ? step.title : "Tutorial" }),
      ]),
      createEl("h2", { text: step ? step.title : "Tutorial" }),
      createEl("div", { className: "tc-tutorial-body" }, [createEl("p", { text: step ? step.body : "" })]),
      createEl("div", { className: "tc-tutorial-actions" }, [
        createEl("div", { className: "left" }, [
          createEl("button", { className: "secondary", text: "Anterior", onClick: prevStep }),
          createEl("button", { className: "secondary", text: "Siguiente", onClick: nextStep }),
        ]),
        createEl("div", { className: "right" }, [
          createEl("button", { className: "ghost", text: "Cerrar", onClick: () => setOpen(false) }),
          createEl("button", { className: "primary", text: "Empezar de nuevo", onClick: restartTour }),
        ]),
      ])
    );
    document.body.appendChild(panel);
    STATE.panel = panel;
    panel.dataset.open = String(STATE.open);
  }

  function updatePanel() {
    STATE.syncLocked = true;
    renderPanel();
    STATE.syncLocked = false;
    updateHighlight();
  }

  function nextStep() {
    if (STATE.index < STEPS.length - 1) {
      STATE.index += 1;
      updatePanel();
    } else {
      localStorage.setItem(STORAGE_KEY, "1");
      setOpen(false);
    }
  }

  function prevStep() {
    if (STATE.index > 0) {
      STATE.index -= 1;
      updatePanel();
    }
  }

  function restartTour() {
    STATE.index = 0;
    localStorage.removeItem(STORAGE_KEY);
    updatePanel();
  }

  function createLauncher() {
    if (STATE.launcher) return;
    const launcher = createEl("button", {
      id: "tc-tutorial-launcher",
      text: "Tutorial",
      onClick: () => {
        if (STATE.open) setOpen(false);
        else setOpen(true);
      },
    });
    document.body.appendChild(launcher);
    STATE.launcher = launcher;
  }

  function ensureUI() {
    const appShell = document.querySelector(".app-shell");
    const pinPage = document.querySelector(".pin-page");

    if (pinPage) {
      if (STATE.launcher) STATE.launcher.remove();
      if (STATE.panel) STATE.panel.remove();
      if (STATE.overlay) STATE.overlay.remove();
      STATE.launcher = null;
      STATE.panel = null;
      STATE.overlay = null;
      clearHighlight();
      return;
    }

    if (!appShell) return;

    createLauncher();

    if (!STATE.overlay) {
      STATE.overlay = createEl("div", { id: "tc-tutorial-overlay" });
      STATE.overlay.addEventListener("click", () => setOpen(false));
      document.body.appendChild(STATE.overlay);
    }
  }

  function startWatchers() {
    if (STATE.timer) return;
    STATE.timer = window.setInterval(() => {
      if (location.pathname !== STATE.currentPath) {
        STATE.currentPath = location.pathname;
        if (STATE.open) updateHighlight();
      }
      if (STATE.open) updateHighlight();
      ensureUI();
    }, 400);

    if (!STATE.observer) {
      STATE.observer = new MutationObserver(() => {
        if (STATE.syncLocked) {
          STATE.syncPending = true;
          return;
        }
        ensureUI();
        if (STATE.open) updateHighlight();
      });
      STATE.observer.observe(document.body, { childList: true, subtree: true });
    }
  }

  function stopWatchers() {
    if (STATE.timer) {
      window.clearInterval(STATE.timer);
      STATE.timer = null;
    }
    if (STATE.observer) {
      STATE.observer.disconnect();
      STATE.observer = null;
    }
  }

  function boot() {
    startWatchers();
    ensureUI();
    if (document.querySelector(".app-shell") && !localStorage.getItem(STORAGE_KEY)) {
      setTimeout(() => setOpen(true), 700);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }

  window.addEventListener("popstate", () => {
    STATE.currentPath = location.pathname;
    if (STATE.open) updateHighlight();
  });
})();
