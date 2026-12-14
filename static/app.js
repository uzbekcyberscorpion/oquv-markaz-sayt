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
