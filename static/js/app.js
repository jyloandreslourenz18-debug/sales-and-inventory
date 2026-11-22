(() => {
  const money = (amount) => new Intl.NumberFormat("en-PH", {
    style: "currency",
    currency: "PHP",
  }).format(amount || 0);

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  const passwordInput = document.querySelector("#password");
  const passwordToggle = document.querySelector("#toggle-password");
  passwordToggle?.addEventListener("click", () => {
    const showPassword = passwordInput.type === "password";
    passwordInput.type = showPassword ? "text" : "password";
    passwordToggle.setAttribute("aria-label", showPassword ? "Hide password" : "Show password");
    passwordToggle.setAttribute("aria-pressed", String(showPassword));
    passwordToggle.title = showPassword ? "Hide password" : "Show password";
    passwordToggle.innerHTML = showPassword
      ? '<svg class="eye-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 3l18 18M10.6 10.6a2 2 0 002.8 2.8"></path><path d="M9.9 5.2A10.7 10.7 0 0112 5c6.4 0 10 7 10 7a16 16 0 01-3 3.8M6.2 6.2C3.5 8.1 2 12 2 12s3.6 7 10 7a10.5 10.5 0 004.1-.8"></path></svg>'
      : '<svg class="eye-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"></path><circle cx="12" cy="12" r="3"></circle></svg>';
  });

  const reportType = document.querySelector("#report-type");
  if (reportType) {
    const updateReportFields = () => {
      const monthly = reportType.value === "monthly";
      document.querySelectorAll(".month-input").forEach((field) => {
        field.style.display = monthly ? "block" : "none";
      });
      document.querySelectorAll(".date-range").forEach((field) => {
        field.style.display = monthly ? "none" : "block";
      });
    };
    reportType.addEventListener("change", updateReportFields);
    updateReportFields();
  }

  const rows = document.querySelector("#sale-items");
  if (!rows) return;

  const recalculate = () => {
    let total = 0;
    rows.querySelectorAll(".sale-line").forEach((row) => {
      const option = row.querySelector(".sale-product").selectedOptions[0];
      const price = Number(option?.dataset.price || 0);
      const quantity = Number(row.querySelector(".sale-quantity").value || 0);
      const subtotal = price * quantity;
      row.querySelector(".sale-price").textContent = money(price);
      row.querySelector(".sale-subtotal").textContent = money(subtotal);
      total += subtotal;
    });
    document.querySelector("#sale-total").textContent = money(total);
  };

  rows.addEventListener("change", recalculate);
  rows.addEventListener("input", recalculate);
  rows.addEventListener("click", (event) => {
    if (!event.target.closest(".remove-sale-item") || rows.children.length <= 1) return;
    event.target.closest(".sale-line").remove();
    recalculate();
  });

  const addItemButton = document.querySelector("#add-sale-item");
  const lineTemplate = document.querySelector("#sale-line-template");
  if (addItemButton && lineTemplate) {
    addItemButton.addEventListener("click", () => {
      rows.append(lineTemplate.content.cloneNode(true));
      recalculate();
    });
  }

  document.querySelector("#sale-form")?.addEventListener("submit", (event) => {
    if (!window.confirm(`Complete this sale for ${document.querySelector("#sale-total").textContent}?`)) {
      event.preventDefault();
    }
  });
  recalculate();
})();
