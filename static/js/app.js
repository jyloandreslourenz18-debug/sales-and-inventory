(() => {
  const money = (amount) => new Intl.NumberFormat("en-PH", {
    style: "currency",
    currency: "PHP",
  }).format(amount || 0);

  const confirmDialog = document.querySelector("#confirm-dialog");
  const confirmIcon = document.querySelector("#confirm-dialog-icon");
  const confirmTitle = document.querySelector("#confirm-dialog-title");
  const confirmMessage = document.querySelector("#confirm-dialog-message");
  const confirmAccept = confirmDialog?.querySelector("[data-confirm-accept]");
  const confirmCancel = confirmDialog?.querySelector("[data-confirm-cancel]");
  const confirmIcons = {
    logout: '<svg viewBox="0 0 24 24" focusable="false"><path d="M10 17l5-5-5-5M15 12H3"/><path d="M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7"/></svg>',
    archive: '<svg viewBox="0 0 24 24" focusable="false"><path d="M3 4h18l-1.5 4H4.5L3 4Z"/><path d="M5 8v12h14V8M12 11v6m-3-3 3 3 3-3"/></svg>',
    restore: '<svg viewBox="0 0 24 24" focusable="false"><path d="M4 10V4m0 0h6M4 4l4 4a8 8 0 1 1-2 8"/><path d="M12 13v5m-2.5-2.5L12 18l2.5-2.5"/></svg>',
    sale: '<svg viewBox="0 0 24 24" focusable="false"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2V3Z"/><path d="M9 8h6m-6 4h3m2 3 1.5 1.5L19 13"/></svg>',
  };
  let pendingConfirmation = null;
  const showConfirmation = ({ title, message, label, icon, variant = "primary", onConfirm }) => {
    if (!confirmDialog || confirmDialog.open) return;
    confirmIcon.dataset.icon = icon;
    confirmIcon.innerHTML = confirmIcons[icon] || confirmIcons.logout;
    confirmTitle.textContent = title;
    confirmMessage.textContent = message;
    confirmAccept.textContent = label;
    confirmAccept.className = `btn btn-${variant}`;
    pendingConfirmation = onConfirm;
    confirmDialog.showModal();
    confirmCancel.focus();
  };

  confirmAccept?.addEventListener("click", () => {
    const onConfirm = pendingConfirmation;
    pendingConfirmation = null;
    confirmDialog.close();
    onConfirm?.();
  });
  confirmCancel?.addEventListener("click", () => {
    confirmDialog.close();
  });
  confirmDialog?.addEventListener("close", () => {
    pendingConfirmation = null;
  });

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (form.dataset.confirmationAccepted === "true") {
        delete form.dataset.confirmationAccepted;
        return;
      }
      event.preventDefault();
      showConfirmation({
        title: form.dataset.confirmTitle || "Confirm action",
        message: form.dataset.confirm,
        label: form.dataset.confirmLabel || "Confirm",
        icon: form.dataset.confirmIcon || "logout",
        variant: form.dataset.confirmVariant || "primary",
        onConfirm: () => {
          if (!form.reportValidity()) return;
          form.dataset.confirmationAccepted = "true";
          form.requestSubmit();
        },
      });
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
  const paymentInput = document.querySelector("#amount-received");
  const paymentMessage = document.querySelector("#payment-message");
  const changeDisplay = document.querySelector("#sale-change");
  const completeButton = document.querySelector("#complete-sale");

  const closeProductPicker = (row) => {
    const search = row.querySelector(".sale-product-search");
    row.querySelector(".sale-product-options").hidden = true;
    search.setAttribute("aria-expanded", "false");
  };

  const filterProducts = (row, searchTerm = row.querySelector(".sale-product-search").value) => {
    const search = searchTerm.trim().toLocaleLowerCase();
    const menu = row.querySelector(".sale-product-options");
    let visibleCount = 0;
    menu.querySelectorAll(".sale-product-option").forEach((option) => {
      option.hidden = Boolean(search && !option.textContent.toLocaleLowerCase().includes(search));
      if (!option.hidden) visibleCount += 1;
    });
    menu.querySelector(".sale-product-empty").hidden = visibleCount > 0;
    menu.hidden = false;
    row.querySelector(".sale-product-search").setAttribute("aria-expanded", "true");
  };

  let productPickerId = 0;
  const setupProductPicker = (row) => {
    const input = row.querySelector(".sale-product-search");
    const menu = row.querySelector(".sale-product-options");
    const select = row.querySelector(".sale-product");
    input.setAttribute("aria-controls", `sale-products-${++productPickerId}`);
    menu.id = input.getAttribute("aria-controls");
    input.setCustomValidity("Choose a product from the list.");
    select.querySelectorAll("option").forEach((option) => {
      if (!option.value) return;
      const item = document.createElement("button");
      item.className = "sale-product-option";
      item.type = "button";
      item.setAttribute("role", "option");
      item.dataset.value = option.value;
      item.textContent = option.textContent;
      menu.insertBefore(item, menu.querySelector(".sale-product-empty"));
    });
  };

  const recalculate = () => {
    let total = 0;
    rows.querySelectorAll(".sale-line").forEach((row) => {
      const option = row.querySelector(".sale-product").selectedOptions[0];
      const hasProduct = Boolean(option?.value);
      const price = Number(option?.dataset.price || 0);
      const stock = Number(option?.dataset.stock);
      const stockIsKnown = hasProduct && Number.isInteger(stock) && stock >= 0;
      const quantityInput = row.querySelector(".sale-quantity");
      const quantity = Number(quantityInput.value || 0);
      const subtotal = Math.round(price * quantity * 100) / 100;
      let stockMessage = "";
      if (hasProduct && !stockIsKnown) {
        stockMessage = "Stock could not be verified. Reload the page.";
      } else if (stockIsKnown && quantity > stock) {
        stockMessage = `Only ${stock} available.`;
      }
      if (stockIsKnown) {
        quantityInput.max = String(stock);
      } else {
        quantityInput.removeAttribute("max");
      }
      quantityInput.setCustomValidity(stockMessage);
      quantityInput.classList.toggle("is-invalid", Boolean(stockMessage));
      row.querySelector(".sale-stock").textContent = stockIsKnown ? `${stock} available` : "—";
      const stockWarning = row.querySelector(".sale-stock-warning");
      stockWarning.textContent = stockMessage;
      stockWarning.hidden = !stockMessage;
      row.querySelector(".sale-price").textContent = money(price);
      row.querySelector(".sale-subtotal").textContent = money(subtotal);
      total = Math.round((total + subtotal) * 100) / 100;
    });
    document.querySelector("#sale-total").textContent = money(total);
    const received = paymentInput.value.trim();
    const receivedAmount = Number(received);
    const paymentFormatIsValid = (
      !paymentInput.validity.badInput &&
      !paymentInput.validity.stepMismatch
    );
    const paymentIsValid = (
      received !== "" &&
      Number.isFinite(receivedAmount) &&
      receivedAmount >= 0 &&
      paymentFormatIsValid
    );
    const receivedCents = paymentIsValid ? Math.round(receivedAmount * 100) : 0;
    const totalCents = Math.round(total * 100);
    const paymentIsEnough = paymentIsValid && receivedCents >= totalCents;
    const allItemsValid = Array.from(rows.querySelectorAll(".sale-line")).every((row) => (
      Boolean(row.querySelector(".sale-product").value) &&
      row.querySelector(".sale-quantity").checkValidity()
    ));

    changeDisplay.textContent = money(
      paymentIsEnough ? (receivedCents - totalCents) / 100 : 0
    );
    if (!received) {
      paymentMessage.textContent = "Enter the amount received to calculate change.";
      paymentMessage.classList.remove("insufficient");
      paymentInput.setCustomValidity("");
    } else if (!paymentFormatIsValid) {
      paymentMessage.textContent = "Enter an amount with up to two decimal places.";
      paymentMessage.classList.add("insufficient");
      paymentInput.setCustomValidity("Payment can have at most two decimal places.");
    } else if (!paymentIsEnough) {
      paymentMessage.textContent = `Payment is short by ${money(Math.max(totalCents - receivedCents, 0) / 100)}.`;
      paymentMessage.classList.add("insufficient");
      paymentInput.setCustomValidity("Payment received must cover the sale total.");
    } else {
      paymentMessage.textContent = "Payment is sufficient.";
      paymentMessage.classList.remove("insufficient");
      paymentInput.setCustomValidity("");
    }
    completeButton.disabled = !allItemsValid || !paymentIsEnough || totalCents <= 0;
  };

  rows.addEventListener("change", (event) => {
    recalculate();
  });
  rows.addEventListener("input", (event) => {
    if (event.target.matches(".sale-product-search")) {
      const row = event.target.closest(".sale-line");
      row.querySelector(".sale-product").value = "";
      event.target.setCustomValidity("Choose a product from the list.");
      filterProducts(row);
    }
    recalculate();
  });
  rows.addEventListener("focusin", (event) => {
    if (!event.target.matches(".sale-product-search")) return;
    event.target.select();
    filterProducts(event.target.closest(".sale-line"), "");
  });
  rows.addEventListener("keydown", (event) => {
    if (!event.target.matches(".sale-product-search")) return;
    const row = event.target.closest(".sale-line");
    if (event.key === "Escape") {
      closeProductPicker(row);
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      row.querySelector(".sale-product-option:not([hidden])")?.focus();
    }
  });
  rows.addEventListener("click", (event) => {
    const productOption = event.target.closest(".sale-product-option");
    if (productOption) {
      const row = productOption.closest(".sale-line");
      const input = row.querySelector(".sale-product-search");
      row.querySelector(".sale-product").value = productOption.dataset.value;
      input.value = productOption.textContent;
      input.setCustomValidity("");
      closeProductPicker(row);
      recalculate();
      return;
    }
    if (event.target.matches(".sale-product-search")) return;
    if (!event.target.closest(".remove-sale-item") || rows.children.length <= 1) return;
    event.target.closest(".sale-line").remove();
    recalculate();
  });
  document.addEventListener("click", (event) => {
    if (event.target.closest(".sale-product-picker")) return;
    rows.querySelectorAll(".sale-line").forEach(closeProductPicker);
  });

  const addItemButton = document.querySelector("#add-sale-item");
  const lineTemplate = document.querySelector("#sale-line-template");
  if (addItemButton && lineTemplate) {
    addItemButton.addEventListener("click", () => {
      const newRow = lineTemplate.content.firstElementChild.cloneNode(true);
      rows.append(newRow);
      setupProductPicker(newRow);
      recalculate();
    });
  }

  const saleForm = document.querySelector("#sale-form");
  let saleConfirmationAccepted = false;
  saleForm?.addEventListener("submit", (event) => {
    if (saleConfirmationAccepted) {
      saleConfirmationAccepted = false;
      return;
    }
    const unselectedRow = Array.from(rows.querySelectorAll(".sale-line"))
      .find((row) => !row.querySelector(".sale-product").value);
    if (unselectedRow) {
      event.preventDefault();
      const input = unselectedRow.querySelector(".sale-product-search");
      input.setCustomValidity("Choose a product from the list.");
      input.reportValidity();
      input.focus();
      filterProducts(unselectedRow);
      return;
    }
    event.preventDefault();
    showConfirmation({
      title: "Complete this sale?",
      message: `Confirm the sale with a total of ${document.querySelector("#sale-total").textContent}.`,
      label: "Complete sale",
      icon: "sale",
      onConfirm: () => {
        if (!saleForm.reportValidity()) return;
        saleConfirmationAccepted = true;
        saleForm.requestSubmit();
      },
    });
  });
  rows.querySelectorAll(".sale-line").forEach(setupProductPicker);
  paymentInput.addEventListener("input", recalculate);
  recalculate();
})();
