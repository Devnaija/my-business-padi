(() => {
  // Smooth scroll reveal observer
  const reveals = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12 }
    );
    reveals.forEach((el) => observer.observe(el));
  } else {
    reveals.forEach((el) => el.classList.add("is-visible"));
  }

  // Command tabs
  const tabBtns = document.querySelectorAll(".tab-btn");
  const tabPanels = document.querySelectorAll(".cmd-list");
  tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      tabBtns.forEach((b) => {
        b.classList.toggle("active", b === btn);
        b.setAttribute("aria-selected", String(b === btn));
      });
      tabPanels.forEach((panel) => {
        panel.classList.toggle("active", panel.id === `tab-${target}`);
      });
    });
  });

  // Interactive WhatsApp -> Google Sheet Simulator
  const waMessages = document.getElementById("waMessages");
  const waStatus = document.getElementById("waStatus");
  const sheetBody = document.getElementById("sheetBody");
  const sheetSyncState = document.getElementById("sheetSyncState");
  const simTotalAmount = document.getElementById("simTotalAmount");
  const simForm = document.getElementById("simForm");
  const simInput = document.getElementById("simInput");
  const chips = document.querySelectorAll(".chip");

  const sales = [
    { item: "Sneakers", qty: 1, total: 125, payment: "Card", customer: "Walk-in" },
    { item: "Hoodies", qty: 2, total: 90, payment: "Zelle", customer: "Mike" },
  ];

  function formatMoney(n) {
    return `$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }

  function animateTotal(from, to) {
    const start = performance.now();
    const duration = 450;
    function tick(now) {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = from + (to - from) * eased;
      simTotalAmount.textContent = formatMoney(current);
      if (progress < 1) requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }

  function nowTime() {
    return new Date().toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" });
  }

  function appendBubble(html, type) {
    const div = document.createElement("div");
    div.className = `msg ${type}`;
    div.innerHTML = `<p>${html}</p><span class="msg-time">${nowTime()}</span>`;
    waMessages.appendChild(div);
    waMessages.scrollTop = waMessages.scrollHeight;
  }

  function appendSheetRow(sale) {
    const tr = document.createElement("tr");
    tr.className = "sheet-row-new";
    tr.innerHTML = `
      <td>${sale.item}</td>
      <td class="mono">${sale.qty}</td>
      <td class="mono">${formatMoney(sale.total)}</td>
      <td><span class="pill">${sale.payment}</span></td>
      <td>${sale.customer}</td>
    `;
    sheetBody.appendChild(tr);
  }

  function parseDemoMessage(text) {
    const raw = text.trim();
    const lower = raw.toLowerCase();

    if (lower === "today" || lower === "total") {
      const sum = sales.reduce((acc, s) => acc + s.total, 0);
      const units = sales.reduce((acc, s) => acc + s.qty, 0);
      return {
        type: "query",
        reply: `<strong>Today's Sales</strong><br>&bull; Transactions: <strong>${sales.length}</strong><br>&bull; Units Sold: <strong>${units}</strong><br>&bull; Total Revenue: <strong>${formatMoney(sum)}</strong>`,
      };
    }

    // Match "sale 3 Espresso @ $5 via Card to Sarah" or "sale 2 caps $40"
    let m = raw.match(/^(?:sale|sold|log)?\s*(\d+)?\s*([a-zA-Z ]+?)\s*@\s*\$?([\d,.]+)/i);
    if (m) {
      const qty = Number(m[1] || 1);
      const unit = Number(m[3].replace(/,/g, ""));
      const total = qty * unit;
      const pay = (raw.match(/\bvia\s+([a-zA-Z ]+?)(?=\s+\b(?:to|for)\b|$)/i) || [])[1] || "Cash";
      const cust = (raw.match(/\b(?:to|for)\s+([a-zA-Z ]+?)(?=\s+\bvia\b|$)/i) || [])[1] || "Walk-in";
      return {
        type: "sale",
        sale: {
          item: m[2].trim().replace(/\b\w/g, (c) => c.toUpperCase()),
          qty,
          total,
          payment: pay.trim().replace(/\b\w/g, (c) => c.toUpperCase()),
          customer: cust.trim().replace(/\b\w/g, (c) => c.toUpperCase()),
        },
      };
    }

    // Match natural language or shorthand with final price
    m = raw.match(/(\d+)\s+([a-zA-Z ]+?)\s+(?:for\s+)?\$?([\d,.]+)/i);
    if (m) {
      const qty = Number(m[1]);
      const rawItem = m[2].replace(/\bto\b.*$/i, "").trim();
      const total = Number(m[3].replace(/,/g, ""));
      const pay = (raw.match(/\b(cash|card|zelle|venmo|paypal)\b/i) || [])[1] || "Cash";
      const cust = (raw.match(/\b(?:to|for)\s+([A-Z][a-z]+)\b/) || [])[1] || "Walk-in";
      return {
        type: "sale",
        sale: {
          item: rawItem.replace(/\b\w/g, (c) => c.toUpperCase()),
          qty,
          total,
          payment: pay.replace(/\b\w/g, (c) => c.toUpperCase()),
          customer: cust,
        },
      };
    }

    return {
      type: "help",
      reply: "Try <code>sale 2 caps $40</code>, <code>sale 3 Espresso @ $5 via Card to Sarah</code>, or <code>today</code>.",
    };
  }

  function handleDemoSend(text) {
    if (!text.trim()) return;
    appendBubble(text, "msg-out");
    waStatus.textContent = "typing...";
    sheetSyncState.textContent = "Syncing...";

    const result = parseDemoMessage(text);
    setTimeout(() => {
      waStatus.textContent = "online";
      if (result.type === "sale") {
        const prevTotal = sales.reduce((acc, s) => acc + s.total, 0);
        sales.push(result.sale);
        const nextTotal = prevTotal + result.sale.total;
        appendSheetRow(result.sale);
        animateTotal(prevTotal, nextTotal);
        sheetSyncState.textContent = "Synced";
        appendBubble(
          `<strong>Sale Saved to Google Sheets</strong><br>` +
            `&bull; Item: <strong>${result.sale.item}</strong><br>` +
            `&bull; Qty: <strong>${result.sale.qty}</strong> &middot; Total: <strong>${formatMoney(result.sale.total)}</strong><br>` +
            `&bull; Payment: ${result.sale.payment} &middot; Customer: ${result.sale.customer}`,
          "msg-in"
        );
      } else {
        sheetSyncState.textContent = "Synced";
        appendBubble(result.reply, "msg-in");
      }
    }, 360);
  }

  chips.forEach((chip) => {
    chip.addEventListener("click", () => {
      handleDemoSend(chip.dataset.msg || "");
    });
  });

  simForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const val = simInput.value;
    simInput.value = "";
    handleDemoSend(val);
  });
})();
