var y = document.getElementById("y");
if (y) y.textContent = new Date().getFullYear();
var form = document.getElementById("f");
if (form) {
  var msg = document.getElementById("msg");
  form.addEventListener("submit", async function (e) {
    e.preventDefault();
    var name = document.getElementById("name").value.trim();
    var phone = document.getElementById("phone").value.trim();
    var course = document.getElementById("course").value;
    if (name.length < 2 || phone.replace(/\D/g, "").length < 9) {
      msg.textContent = "Iltimos, ism va telefon raqamni toʻgʻri kiriting.";
      return;
    }
    msg.textContent = "Yuborilmoqda...";
    try {
      var r = await fetch("/api/lead", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: name, phone: phone, course: course })
      });
      if (!r.ok) throw new Error("server");
      msg.textContent = "Rahmat, " + name + "! Tez orada siz bilan bogʻlanamiz.";
      form.reset();
    } catch (err) {
      msg.textContent = "Xatolik yuz berdi. Iltimos, telefon orqali bogʻlaning.";
    }
  });
}
