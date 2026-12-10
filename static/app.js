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

  // Ariza formalari
  document.querySelectorAll(".lead-form").forEach(function (form) {
    var msg = form.querySelector(".form-msg");
    var btn = form.querySelector("button[type=submit]");
    var say = function (text, cls) { msg.textContent = text; msg.className = "form-msg " + (cls || ""); };
    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      var data = {
        name: form.elements["name"].value.trim(),
        phone: form.elements["phone"].value.trim(),
        course: form.elements["course"].value,
        website: form.elements["website"] ? form.elements["website"].value : ""
      };
      if (data.name.length < 2 || data.phone.replace(/\D/g, "").length < 9) {
        say("Iltimos, ism va telefon raqamni toʻgʻri kiriting.", "err");
        return;
      }
      btn.disabled = true;
      say("Yuborilmoqda...");
      try {
        var r = await fetch("/api/lead", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data)
        });
        if (!r.ok) throw new Error("server");
        say("✅ Rahmat, " + data.name + "! Tez orada siz bilan bogʻlanamiz.", "ok");
        form.reset();
      } catch (err) {
        say("Xatolik yuz berdi. Iltimos, telefon orqali bogʻlaning.", "err");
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
