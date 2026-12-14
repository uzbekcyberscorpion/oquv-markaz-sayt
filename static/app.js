(function () {
  var y = document.getElementById("y");
  if (y) y.textContent = new Date().getFullYear();

  // Mobil menyu
  var burger = document.querySelector(".burger");
  if (burger) {
    burger.addEventListener("click", function () {
      var open = document.body.classList.toggle("nav-open");
      burger.setAttribute("aria-expanded", open ? "true" : "false");
    });
    document.querySelectorAll(".main-nav a").forEach(function (a) {
      a.addEventListener("click", function () { document.body.classList.remove("nav-open"); });
    });
  }

  // Admin panel (telefonda): bo'limlar menyusi yangi sahifada boshiga qaytib ketmasin.
  // Surilgan joy eslab qolinadi, tanlangan bo'lim esa doim ko'rinib turadi.
  var panelMenu = document.querySelector(".side .menu");
  if (panelMenu && panelMenu.scrollWidth > panelMenu.clientWidth) {
    var KEY = "panelMenuScroll";
    try {
      var saved = parseInt(sessionStorage.getItem(KEY), 10);
      if (!isNaN(saved)) panelMenu.scrollLeft = saved;
    } catch (e) {}
    var active = panelMenu.querySelector("a.on");
    if (active) {
      var left = active.getBoundingClientRect().left - panelMenu.getBoundingClientRect().left + panelMenu.scrollLeft;
      var right = left + active.offsetWidth;
      if (left < panelMenu.scrollLeft || right > panelMenu.scrollLeft + panelMenu.clientWidth) {
        panelMenu.scrollLeft = left - (panelMenu.clientWidth - active.offsetWidth) / 2;
      }
    }
    var remember = function () {
      if (panelMenu.parentNode.classList.contains("open")) return;
      try { sessionStorage.setItem(KEY, String(Math.round(panelMenu.scrollLeft))); } catch (e) {}
    };
    panelMenu.addEventListener("scroll", remember, { passive: true });
    panelMenu.addEventListener("click", remember);
  }

  // Admin panel (telefonda): ☰ tugmasi hamma bo'limlarni ro'yxat qilib ochadi
  var menuToggle = document.querySelector(".side .menu-toggle");
  if (menuToggle) {
    var side = menuToggle.parentNode;
    var setOpen = function (open) {
      side.classList.toggle("open", open);
      menuToggle.setAttribute("aria-expanded", open ? "true" : "false");
    };
    menuToggle.addEventListener("click", function () { setOpen(!side.classList.contains("open")); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") setOpen(false); });
    document.addEventListener("click", function (e) {
      if (side.classList.contains("open") && !side.contains(e.target)) setOpen(false);
    });
  }

  // Til tanlash ro'yxati: tashqariga bosilganda yoki Esc bilan yopiladi
  var langMenu = document.querySelector(".lang-menu");
  if (langMenu) {
    document.addEventListener("click", function (e) {
      if (langMenu.open && !langMenu.contains(e.target)) langMenu.open = false;
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && langMenu.open) { langMenu.open = false; langMenu.querySelector("summary").focus(); }
    });
  }

  // Yangi yil: sekin yog'ayotgan mayda qor. Kam, shaffof va hech narsani to'smaydi;
  // "harakatni kamaytirish" yoqilgan qurilmalarda va yashirin tabda ishlamaydi.
  var snow = document.querySelector("canvas.snow");
  var calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (snow && snow.getContext && !calm) {
    var ctx = snow.getContext("2d");
    var dark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    var tint = dark ? "255,255,255" : "120,150,205";
    var flakes = [], W = 0, H = 0, last = 0, running = false;
    var make = function (top) {
      var big = Math.random() < 0.18;
      return { x: Math.random() * W, y: top ? -10 : Math.random() * H, big: big,
               r: big ? 6 + Math.random() * 4 : 1 + Math.random() * 1.8,
               vy: 18 + Math.random() * 30, sway: 10 + Math.random() * 20, ph: Math.random() * 6.28,
               a: (big ? 0.35 : 0.45) + Math.random() * 0.35 };
    };
    var resize = function () {
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      W = window.innerWidth; H = window.innerHeight;
      snow.width = W * dpr; snow.height = H * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      var want = Math.round(Math.min(45, W / 28));
      while (flakes.length < want) flakes.push(make(false));
      flakes.length = want;
    };
    var star = function (f) {  // kichik ❄: uchta kesishgan chiziq
      ctx.beginPath();
      for (var k = 0; k < 3; k++) {
        var ang = f.ph + k * Math.PI / 3, dx = Math.cos(ang) * f.r, dy = Math.sin(ang) * f.r;
        ctx.moveTo(f.x - dx, f.y - dy); ctx.lineTo(f.x + dx, f.y + dy);
      }
      ctx.stroke();
    };
    var frame = function (t) {
      var dt = Math.min(0.05, (t - (last || t)) / 1000); last = t;
      ctx.clearRect(0, 0, W, H);
      ctx.lineWidth = 1.2;
      for (var i = 0; i < flakes.length; i++) {
        var f = flakes[i];
        f.y += f.vy * dt; f.ph += dt * 0.8;
        var x = f.x + Math.sin(f.ph) * f.sway * 0.3;
        if (f.y > H + 12) { flakes[i] = make(true); continue; }
        if (f.big) { ctx.strokeStyle = "rgba(" + tint + "," + f.a + ")"; star({ x: x, y: f.y, r: f.r, ph: f.ph * 0.3 }); }
        else { ctx.fillStyle = "rgba(" + tint + "," + f.a + ")"; ctx.beginPath(); ctx.arc(x, f.y, f.r, 0, 6.283); ctx.fill(); }
      }
      if (document.hidden) { running = false; return; }
      requestAnimationFrame(frame);
    };
    var start = function () {
      if (running) return;
      running = true; last = 0; requestAnimationFrame(frame);
    };
    resize();
    window.addEventListener("resize", resize, { passive: true });
    document.addEventListener("visibilitychange", function () { if (!document.hidden) start(); });
    start();
  }

  // Sahifa pastga aylantirilganda sarlavhaga soya
  var header = document.querySelector(".site-header");
  if (header) {
    var onScroll = function () { header.classList.toggle("scrolled", window.scrollY > 8); };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  // Bo'limlar paydo bo'lish animatsiyasi
  var items = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window && items.length) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
      });
    }, { rootMargin: "0px 0px -40px 0px" });
    items.forEach(function (el) { io.observe(el); });
    // Har ehtimolga qarshi: 3 soniyadan keyin hammasi ko'rinadi
    setTimeout(function () { items.forEach(function (el) { el.classList.add("in"); }); }, 3000);
  } else {
    items.forEach(function (el) { el.classList.add("in"); });
  }

  // Ariza formalari (matnlar formaning data-msg-* atributlaridan: o'zbekcha yoki ruscha)
  document.querySelectorAll(".lead-form").forEach(function (form) {
    var msg = form.querySelector(".form-msg");
    var btn = form.querySelector("button[type=submit]");
    var t = function (key) { return form.getAttribute("data-msg-" + key) || ""; };
    var say = function (text, cls) { msg.textContent = text; msg.className = "form-msg " + (cls || ""); };
    var field = function (name) { return form.elements[name]; };
    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      var data = {
        name: field("name").value.trim(),
        phone: field("phone").value.trim(),
        course: field("course").value,
        website: field("website") ? field("website").value : "",
        consent: field("consent") && field("consent").checked ? "1" : ""
      };
      if (data.name.length < 2 || data.phone.replace(/\D/g, "").length < 9) { say(t("invalid"), "err"); return; }
      if (!data.consent) { say(t("consent"), "err"); return; }
      btn.disabled = true;
      say(t("sending"));
      try {
        var r = await fetch(form.getAttribute("action") || "/api/lead", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data)
        });
        if (!r.ok) throw new Error("server");
        say("✅ " + t("ok").replace("{name}", data.name), "ok");
        form.reset();
        var ym = document.body.getAttribute("data-ym");
        if (ym && window.ym) window.ym(+ym, "reachGoal", "lead");
        if (window.gtag) window.gtag("event", "generate_lead");
      } catch (err) {
        say(t("error"), "err");
      } finally {
        btn.disabled = false;
      }
    });
  });

  // O'chirishdan oldin tasdiqlash (admin panel)
  document.querySelectorAll("form[data-confirm]").forEach(function (f) {
    f.addEventListener("submit", function (e) {
      if (!confirm(f.getAttribute("data-confirm"))) e.preventDefault();
    });
  });

  // Guruh formasida kurs tanlanganda narxni to'ldirish (admin panel)
  var courseSel = document.getElementById("course_sel");
  var priceInp = document.getElementById("price_inp");
  if (courseSel && priceInp) {
    courseSel.addEventListener("change", function () {
      var opt = courseSel.selectedOptions[0];
      if (opt && opt.dataset.price && !priceInp.value) priceInp.value = opt.dataset.price;
    });
  }
})();
