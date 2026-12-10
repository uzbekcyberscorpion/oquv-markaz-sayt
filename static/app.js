var y = document.getElementById("y");
if (y) y.textContent = new Date().getFullYear();

// Ariza formasi
var form = document.getElementById("f");
if (form) {
  var msg = document.getElementById("msg");
  form.addEventListener("submit", async function (e) {
    e.preventDefault();
    var name = document.getElementById("name").value.trim();
    var phone = document.getElementById("phone").value.trim();
    var course = document.getElementById("course").value;
    var website = document.getElementById("website");
    if (name.length < 2 || phone.replace(/\D/g, "").length < 9) {
      msg.textContent = "Iltimos, ism va telefon raqamni toʻgʻri kiriting.";
      return;
    }
    msg.textContent = "Yuborilmoqda...";
    try {
      var r = await fetch("/api/lead", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name, phone: phone, course: course, website: website ? website.value : "" })
      });
      if (!r.ok) throw new Error("server");
      msg.textContent = "Rahmat, " + name + "! Tez orada siz bilan bogʻlanamiz.";
      form.reset();
    } catch (err) {
      msg.textContent = "Xatolik yuz berdi. Iltimos, telefon orqali bogʻlaning.";
    }
  });
}

// O'chirishdan oldin tasdiqlash
document.querySelectorAll("form[data-confirm]").forEach(function (f) {
  f.addEventListener("submit", function (e) {
    if (!confirm(f.getAttribute("data-confirm"))) e.preventDefault();
  });
});

// Guruh formasida kurs tanlanganda narxni avtomatik to'ldirish
var courseSel = document.getElementById("course_sel");
var priceInp = document.getElementById("price_inp");
if (courseSel && priceInp) {
  courseSel.addEventListener("change", function () {
    var opt = courseSel.selectedOptions[0];
    if (opt && opt.dataset.price && !priceInp.value) priceInp.value = opt.dataset.price;
  });
}
