let lastDashboardData = null;
let currentFxRate = 22.54; // 1 MYR = X INR
let converterSourceCurrency = "MYR";
let fxTrendRates = [];
let fxTrendRangeStart = null;
let fxTrendRangeEnd = null;
let fxTrendGeometry = null;
let fxTrendHoverIndex = null;

function formatINR(val) {
    return "₹ " + parseFloat(val || 0).toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

function formatMYR(val) {
    return new Intl.NumberFormat("en-MY", {
        style: "currency",
        currency: "MYR",
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    }).format(parseFloat(val || 0));
}

function formatByCurrency(val, currency) {
    return currency === "INR" ? formatINR(val) : formatMYR(val);
}

function updateFxDisplay(rate, sourceText, updatedAt) {
    currentFxRate = parseFloat(rate) > 0 ? parseFloat(rate) : 22.54;
    const inputEl = document.getElementById("fxMyrToInrInput");
    const recipEl = document.getElementById("fxReciprocalText");
    const badgeEl = document.getElementById("fxSourceBadge");

    if (inputEl) inputEl.value = currentFxRate.toFixed(4);
    if (recipEl) recipEl.textContent = `(1 INR = RM ${(1 / currentFxRate).toFixed(4)})`;
    if (badgeEl) {
        badgeEl.textContent = updatedAt && updatedAt !== "-"
            ? `${sourceText} · ${updatedAt}`
            : sourceText;
    }
    updateCurrencyConverter();
}

function updateCurrencyConverter(sourceCurrency = converterSourceCurrency) {
    converterSourceCurrency = sourceCurrency;
    const myrInput = document.getElementById("converterMyrInput");
    const inrInput = document.getElementById("converterInrInput");
    if (!myrInput || !inrInput) return;

    const sourceInput = sourceCurrency === "MYR" ? myrInput : inrInput;
    const targetInput = sourceCurrency === "MYR" ? inrInput : myrInput;
    const amount = parseFloat(sourceInput.value);
    if (sourceInput.value.trim() === "" || !Number.isFinite(amount) || amount < 0) {
        targetInput.value = "";
        return;
    }

    const convertedAmount = sourceCurrency === "MYR"
        ? amount * currentFxRate
        : amount / currentFxRate;
    targetInput.value = convertedAmount.toFixed(2);
}

async function persistFxRate(rateVal, sourceLabel) {
    try {
        const res = await fetch("/api/fx-rate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ myr_to_inr: rateVal, source: sourceLabel })
        });
        const json = await res.json();
        if (json.status === "success" && json.data) {
            updateFxDisplay(json.data.myr_to_inr, json.data.source, json.data.updated_at);
            if (lastDashboardData) {
                const activeCurrency = document.getElementById("dashCurrencySelect")?.value || "MYR";
                renderCurrencySection(lastDashboardData, activeCurrency);
            }
            return true;
        }
        console.error("Failed to save FX rate:", json.message || "Unexpected response");
    } catch (err) {
        console.error("Failed to cache FX rate:", err);
    }
    return false;
}

function round4(val) {
    return Math.round(parseFloat(val) * 10000) / 10000;
}

async function loadFxRate(forceLive = false) {
    const badgeEl = document.getElementById("fxSourceBadge");
    if (badgeEl) badgeEl.textContent = forceLive ? "Fetching live..." : "Loading...";

    try {
        const provider = document.getElementById("fxProviderSelect")?.value || "frankfurter";
        const params = new URLSearchParams({ provider });
        if (forceLive) params.set("force", "1");
        else params.set("daily", "1");

        const res = await fetch(`/api/fx-rate?${params.toString()}`, { cache: "no-store" });
        const json = await res.json();
        if (!res.ok || json.status !== "success" || !json.data) {
            throw new Error(json.message || "Unable to load the exchange rate.");
        }

        updateFxDisplay(json.data.myr_to_inr, json.data.source, json.data.updated_at);
        if (lastDashboardData) {
            const activeCurrency = document.getElementById("dashCurrencySelect")?.value || "MYR";
            renderCurrencySection(lastDashboardData, activeCurrency);
        }
    } catch (err) {
        console.error("Failed to load FX rate:", err);
        if (badgeEl) badgeEl.textContent = "Rate unavailable";
    }
}

async function collectOtherFxProvider(provider) {
    const params = new URLSearchParams({
        provider,
        daily: "1",
        background: "1"
    });
    try {
        const response = await fetch(`/api/fx-rate?${params.toString()}`, { cache: "no-store" });
        const json = await response.json();
        if (!response.ok || json.status !== "success" || !json.data) {
            throw new Error(json.message || "Unable to collect the other provider's rate.");
        }
    } catch (error) {
        console.error("Failed to collect the other FX provider's rate:", error);
    }
}

function formatFxDate(date) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
}

function getFxTrendRange() {
    const range = document.getElementById("fxTrendRange")?.value || "30";
    if (range === "custom") {
        return {
            from: document.getElementById("fxTrendFromDate")?.value,
            to: document.getElementById("fxTrendToDate")?.value
        };
    }

    const toDate = new Date();
    const fromDate = new Date(toDate);
    fromDate.setDate(fromDate.getDate() - (parseInt(range, 10) - 1));
    return { from: formatFxDate(fromDate), to: formatFxDate(toDate) };
}

function renderFxTrendChart(rates, fromDate, toDate) {
    const canvas = document.getElementById("fxTrendChart");
    const emptyEl = document.getElementById("fxTrendEmpty");
    const errorEl = document.getElementById("fxTrendError");
    const tooltipEl = document.getElementById("fxTrendTooltip");
    const latestEl = document.getElementById("fxTrendLatest");
    const changeEl = document.getElementById("fxTrendChange");
    const daysEl = document.getElementById("fxTrendDays");

    if (errorEl) errorEl.hidden = true;
    tooltipEl.hidden = true;
    fxTrendHoverIndex = null;
    if (daysEl) daysEl.textContent = String(rates.length);

    if (!rates.length) {
        fxTrendRates = [];
        fxTrendGeometry = null;
        canvas.hidden = true;
        emptyEl.textContent = "No saved rates for this range yet. Rates are recorded when the app fetches or applies a rate, starting now.";
        emptyEl.hidden = false;
        latestEl.textContent = "—";
        changeEl.textContent = "—";
        changeEl.classList.remove("is-negative");
        return;
    }

    canvas.hidden = false;
    emptyEl.hidden = true;
    fxTrendRates = rates;
    fxTrendRangeStart = Date.parse(`${fromDate}T00:00:00Z`);
    fxTrendRangeEnd = Date.parse(`${toDate}T00:00:00Z`);
    const firstRate = Number(rates[0].myr_to_inr);
    const latestRate = Number(rates[rates.length - 1].myr_to_inr);
    const delta = latestRate - firstRate;
    const percentChange = firstRate ? (delta / firstRate) * 100 : 0;
    latestEl.textContent = `${latestRate.toFixed(4)} INR`;
    changeEl.textContent = `${delta >= 0 ? "+" : ""}${delta.toFixed(4)} (${percentChange >= 0 ? "+" : ""}${percentChange.toFixed(2)}%)`;
    changeEl.classList.toggle("is-negative", delta < 0);

    canvas.setAttribute("aria-label", `MYR to INR rate history, latest ${latestRate.toFixed(4)} INR for 1 MYR`);
    drawFxTrendChart();
}

function drawFxTrendChart() {
    const canvas = document.getElementById("fxTrendChart");
    const rates = fxTrendRates;
    if (!canvas || canvas.hidden || !rates.length) return;

    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;

    const pixelRatio = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * pixelRatio);
    canvas.height = Math.round(height * pixelRatio);
    const ctx = canvas.getContext("2d");
    ctx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    ctx.clearRect(0, 0, width, height);

    const values = rates.map(rate => Number(rate.myr_to_inr));
    const observationTimes = rates.map(rate => Date.parse(`${rate.date}T00:00:00Z`));
    const dataMin = Math.min(...values);
    const dataMax = Math.max(...values);
    const spread = dataMax - dataMin;
    const padding = Math.max(spread * 0.15, dataMax * 0.01, 0.01);
    const minValue = dataMin - padding;
    const maxValue = dataMax + padding;
    const plot = { left: 66, right: width - 18, top: 20, bottom: height - 48 };
    const plotWidth = plot.right - plot.left;
    const plotHeight = plot.bottom - plot.top;
    const dayMs = 24 * 60 * 60 * 1000;
    const rangeDays = Math.max(1, Math.round((fxTrendRangeEnd - fxTrendRangeStart) / dayMs));
    const pointX = index => plot.left
        + ((observationTimes[index] - fxTrendRangeStart) / (rangeDays * dayMs)) * plotWidth;
    const pointY = value => plot.bottom - ((value - minValue) / (maxValue - minValue)) * plotHeight;
    const points = values.map((value, index) => ({
        x: pointX(index),
        y: pointY(value),
        date: rates[index].date,
        value,
        timestamp: observationTimes[index]
    }));
    fxTrendGeometry = { points, plot, dayMs };

    ctx.font = "12px Segoe UI, sans-serif";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (let tick = 0; tick <= 4; tick += 1) {
        const y = plot.top + (plotHeight * tick) / 4;
        const value = maxValue - ((maxValue - minValue) * tick) / 4;
        ctx.strokeStyle = "#e2e8f0";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(plot.left, y);
        ctx.lineTo(plot.right, y);
        ctx.stroke();
        ctx.fillStyle = "#64748b";
        ctx.fillText(value.toFixed(2), plot.left - 10, y);
    }

    ctx.save();
    ctx.translate(17, plot.top + plotHeight / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.fillStyle = "#334155";
    ctx.font = "600 12px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("INR per 1 MYR", 0, 0);
    ctx.restore();

    if (fxTrendHoverIndex !== null && points[fxTrendHoverIndex]) {
        const hoveredPoint = points[fxTrendHoverIndex];
        ctx.beginPath();
        ctx.moveTo(hoveredPoint.x, plot.top);
        ctx.lineTo(hoveredPoint.x, plot.bottom);
        ctx.strokeStyle = "#94a3b8";
        ctx.lineWidth = 1;
        ctx.setLineDash([4, 4]);
        ctx.stroke();
        ctx.setLineDash([]);
    }

    for (let index = 0; index < rates.length - 1; index += 1) {
        const dayGap = Math.round((observationTimes[index + 1] - observationTimes[index]) / dayMs);
        if (dayGap !== 1) continue;
        ctx.beginPath();
        ctx.moveTo(points[index].x, points[index].y);
        ctx.lineTo(points[index + 1].x, points[index + 1].y);
        ctx.strokeStyle = "#0f766e";
        ctx.lineWidth = 2.5;
        ctx.lineCap = "round";
        ctx.stroke();
    }

    rates.forEach((rate, index) => {
        ctx.beginPath();
        const point = points[index];
        const isHovered = index === fxTrendHoverIndex;
        ctx.arc(point.x, point.y, isHovered ? 6 : (rates.length === 1 ? 5 : 3), 0, Math.PI * 2);
        ctx.fillStyle = isHovered ? "#115e59" : "#0f766e";
        ctx.fill();
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 2;
        ctx.stroke();
    });

    const tickCount = Math.min(rangeDays + 1, 7);
    ctx.fillStyle = "#64748b";
    ctx.font = "11px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (let tick = 0; tick < tickCount; tick += 1) {
        const dayOffset = tickCount === 1
            ? 0
            : Math.round((tick * rangeDays) / (tickCount - 1));
        const x = plot.left + (dayOffset / rangeDays) * plotWidth;
        const dateLabel = new Date(fxTrendRangeStart + dayOffset * dayMs).toISOString().slice(5, 10);
        ctx.fillText(dateLabel, x, plot.bottom + 12);
    }
}

function distanceToFxSegment(x, y, start, end) {
    const dx = end.x - start.x;
    const dy = end.y - start.y;
    const lengthSquared = dx * dx + dy * dy;
    const ratio = lengthSquared
        ? Math.max(0, Math.min(1, ((x - start.x) * dx + (y - start.y) * dy) / lengthSquared))
        : 0;
    const closestX = start.x + ratio * dx;
    const closestY = start.y + ratio * dy;
    return { distance: Math.hypot(x - closestX, y - closestY), ratio };
}

function handleFxTrendPointerMove(event) {
    const canvas = document.getElementById("fxTrendChart");
    const tooltip = document.getElementById("fxTrendTooltip");
    if (!fxTrendGeometry || !fxTrendRates.length || canvas.hidden) return;

    const bounds = canvas.getBoundingClientRect();
    const x = event.clientX - bounds.left;
    const y = event.clientY - bounds.top;
    let nearestIndex = null;
    let nearestDistance = Infinity;

    fxTrendGeometry.points.forEach((point, index) => {
        const distance = Math.hypot(x - point.x, y - point.y);
        if (distance < nearestDistance) {
            nearestDistance = distance;
            nearestIndex = index;
        }
    });

    for (let index = 0; index < fxTrendGeometry.points.length - 1; index += 1) {
        const start = fxTrendGeometry.points[index];
        const end = fxTrendGeometry.points[index + 1];
        if (Math.round((end.timestamp - start.timestamp) / fxTrendGeometry.dayMs) !== 1) continue;
        const segment = distanceToFxSegment(x, y, start, end);
        if (segment.distance < nearestDistance) {
            nearestDistance = segment.distance;
            nearestIndex = segment.ratio < 0.5 ? index : index + 1;
        }
    }

    if (nearestDistance > 14 || nearestIndex === null) {
        if (fxTrendHoverIndex !== null) {
            fxTrendHoverIndex = null;
            tooltip.hidden = true;
            drawFxTrendChart();
        }
        return;
    }

    if (fxTrendHoverIndex !== nearestIndex) {
        fxTrendHoverIndex = nearestIndex;
        drawFxTrendChart();
    }

    const point = fxTrendGeometry.points[nearestIndex];
    const rate = fxTrendRates[nearestIndex];
    const wrapper = canvas.parentElement;
    const providerDate = rate.rate_date && rate.rate_date !== rate.date
        ? ` · provider rate date ${rate.rate_date}`
        : "";
    tooltip.textContent =
        `${rate.date} · 1 MYR = ${Number(rate.myr_to_inr).toFixed(4)} INR${providerDate}`;
    tooltip.hidden = false;
    const left = canvas.offsetLeft + point.x - tooltip.offsetWidth / 2;
    const top = canvas.offsetTop + point.y - tooltip.offsetHeight - 10;
    tooltip.style.left = `${Math.max(8, Math.min(left, wrapper.clientWidth - tooltip.offsetWidth - 8))}px`;
    tooltip.style.top = `${Math.max(8, top)}px`;
}

function clearFxTrendPointer() {
    const tooltip = document.getElementById("fxTrendTooltip");
    if (fxTrendHoverIndex === null) return;
    fxTrendHoverIndex = null;
    tooltip.hidden = true;
    drawFxTrendChart();
}

async function loadFxTrendHistory() {
    const range = getFxTrendRange();
    const errorEl = document.getElementById("fxTrendError");
    const emptyEl = document.getElementById("fxTrendEmpty");
    const providerSelect = document.getElementById("fxProviderSelect");
    const provider = providerSelect?.value || "frankfurter";
    const providerName = providerSelect?.selectedOptions?.[0]?.textContent.trim()
        || "Frankfurter (reference)";
    const providerNameEl = document.getElementById("fxTrendProviderName");
    if (providerNameEl) providerNameEl.textContent = providerName;
    if (!range.from || !range.to) {
        errorEl.textContent = "Choose both a start and end date.";
        errorEl.hidden = false;
        return;
    }
    if (range.from > range.to) {
        errorEl.textContent = "Start date must be on or before end date.";
        errorEl.hidden = false;
        return;
    }

    errorEl.hidden = true;
    fxTrendRates = [];
    fxTrendGeometry = null;
    fxTrendHoverIndex = null;
    document.getElementById("fxTrendTooltip").hidden = true;
    document.getElementById("fxTrendChart").hidden = true;
    emptyEl.textContent = "Loading rate history...";
    emptyEl.hidden = false;
    try {
        const params = new URLSearchParams({
            provider,
            from_date: range.from,
            to_date: range.to
        });
        const response = await fetch(`/api/fx-rate/history?${params.toString()}`, { cache: "no-store" });
        const json = await response.json();
        if (!response.ok || json.status !== "success" || !Array.isArray(json.data)) {
            throw new Error(json.message || "Unable to load exchange-rate history.");
        }
        renderFxTrendChart(json.data, range.from, range.to);
    } catch (error) {
        console.error("Failed to load FX rate history:", error);
        emptyEl.hidden = true;
        errorEl.textContent = error.message || "Unable to load exchange-rate history.";
        errorEl.hidden = false;
    }
}

function openFxTrends() {
    const modal = document.getElementById("fxTrendsModal");
    const today = formatFxDate(new Date());
    const fromDate = new Date();
    fromDate.setDate(fromDate.getDate() - 29);
    document.getElementById("fxTrendFromDate").value = formatFxDate(fromDate);
    document.getElementById("fxTrendToDate").value = today;
    document.getElementById("fxTrendRange").value = "30";
    document.getElementById("fxTrendCustomDates").hidden = true;
    setFxTrendsMaximized(false);
    modal.hidden = false;
    document.getElementById("closeFxTrendsBtn").focus();
    loadFxTrendHistory();
}

function setFxTrendsMaximized(isMaximized) {
    const modal = document.getElementById("fxTrendsModal");
    const dialog = document.querySelector(".fx-trends-dialog");
    const button = document.getElementById("fxTrendsMaximizeBtn");
    const maximizeIcon = document.querySelector(".fx-trends-maximize-icon");
    const restoreIcon = document.querySelector(".fx-trends-restore-icon");
    if (!modal || !dialog || !button || !maximizeIcon || !restoreIcon) return;

    modal.classList.toggle("is-maximized", isMaximized);
    dialog.classList.toggle("is-maximized", isMaximized);
    maximizeIcon.hidden = isMaximized;
    restoreIcon.hidden = !isMaximized;
    button.setAttribute("aria-label", isMaximized ? "Restore trends size" : "Maximize trends");
    button.setAttribute("aria-pressed", String(isMaximized));
    button.title = isMaximized ? "Restore default size" : "Maximize";
    window.requestAnimationFrame(drawFxTrendChart);
}

function closeFxTrends() {
    document.getElementById("fxTrendsModal").hidden = true;
    setFxTrendsMaximized(false);
    clearFxTrendPointer();
    document.getElementById("fxTrendsBtn").focus();
}

async function saveManualFxRate() {
    const inputEl = document.getElementById("fxMyrToInrInput");
    const rateVal = parseFloat(inputEl?.value || 0);
    if (rateVal <= 0) return;
    await persistFxRate(round4(rateVal), "Manual Override");
}

function initializeStatementDatePicker(prefix) {
    const dateInput = document.getElementById(`${prefix}Date`);
    const yearSelect = document.getElementById(`${prefix}Year`);
    const monthSelect = document.getElementById(`${prefix}Month`);
    const dayTrigger = document.getElementById(`${prefix}DayTrigger`);
    const calendar = document.getElementById(`${prefix}Calendar`);
    const dayGrid = document.getElementById(`${prefix}DayGrid`);
    if (!dateInput || !yearSelect || !monthSelect || !dayTrigger || !calendar || !dayGrid) return;

    const monthNames = [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December"
    ];
    monthNames.forEach((monthName, index) => {
        const option = document.createElement("option");
        option.value = String(index + 1);
        option.textContent = monthName;
        monthSelect.appendChild(option);
    });

    const lastYear = new Date().getFullYear() + 10;
    for (let year = lastYear; year >= 1900; year -= 1) {
        const option = document.createElement("option");
        option.value = String(year);
        option.textContent = String(year);
        yearSelect.appendChild(option);
    }

    const setCalendarOpen = (isOpen) => {
        calendar.hidden = !isOpen;
        dayTrigger.setAttribute("aria-expanded", String(isOpen));
    };

    const updateDayTrigger = () => {
        const selectedDay = dateInput.value ? Number(dateInput.value.slice(-2)) : 0;
        dayTrigger.textContent = selectedDay ? String(selectedDay) : "Choose day";
        dayTrigger.setAttribute(
            "aria-label",
            selectedDay ? `Change ${prefix === "stmtFrom" ? "from" : "to"} day (${selectedDay})` : `Choose ${prefix === "stmtFrom" ? "from" : "to"} day`
        );
    };

    const renderCalendar = () => {
        const year = Number(yearSelect.value);
        const month = Number(monthSelect.value);
        dayGrid.innerHTML = "";
        dayTrigger.disabled = !year || !month;
        if (!year || !month) return;

        const firstWeekday = new Date(year, month - 1, 1).getDay();
        const dayCount = new Date(year, month, 0).getDate();
        for (let blank = 0; blank < firstWeekday; blank += 1) {
            const emptyCell = document.createElement("span");
            emptyCell.className = "stmt-day-cell is-empty";
            emptyCell.setAttribute("aria-hidden", "true");
            dayGrid.appendChild(emptyCell);
        }

        for (let day = 1; day <= dayCount; day += 1) {
            const dayButton = document.createElement("button");
            const dateValue = `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
            dayButton.type = "button";
            dayButton.className = "stmt-day-cell";
            dayButton.textContent = String(day);
            dayButton.setAttribute("aria-label", `Day ${day}`);
            dayButton.setAttribute("aria-pressed", String(dateInput.value === dateValue));
            if (dateInput.value === dateValue) dayButton.classList.add("is-selected");
            dayButton.addEventListener("click", () => {
                dateInput.value = dateValue;
                updateDayTrigger();
                setCalendarOpen(false);
                renderCalendar();
            });
            dayGrid.appendChild(dayButton);
        }
    };

    const updateDateFromParts = () => {
        const year = Number(yearSelect.value);
        const month = Number(monthSelect.value);
        const selectedDay = dateInput.value ? Number(dateInput.value.slice(-2)) : 0;

        if (!year || !month) {
            dateInput.value = "";
        } else if (selectedDay) {
            const dayCount = new Date(year, month, 0).getDate();
            if (selectedDay <= dayCount) {
                dateInput.value = `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}-${String(selectedDay).padStart(2, "0")}`;
            } else {
                dateInput.value = "";
            }
        }

        updateDayTrigger();
        renderCalendar();
    };

    yearSelect.addEventListener("change", updateDateFromParts);
    monthSelect.addEventListener("change", updateDateFromParts);
    dayTrigger.addEventListener("click", () => setCalendarOpen(calendar.hidden));
    document.addEventListener("click", (event) => {
        if (!calendar.contains(event.target) && !dayTrigger.contains(event.target)) {
            setCalendarOpen(false);
        }
    });
    updateDayTrigger();
    renderCalendar();
}

function openStatementReport(autoPrint = false) {
    const moduleVal = document.getElementById("stmtModuleSelect")?.value || "expenses";
    const rangeVal = document.getElementById("stmtRangeSelect")?.value || "month";
    const yearVal = document.getElementById("dashYearSelect")?.value || "";
    const monthVal = document.getElementById("dashMonthSelect")?.value || "";

    const params = new URLSearchParams();
    params.set("module", moduleVal);
    params.set("range_type", rangeVal);
    if (yearVal) params.set("year", yearVal);
    if (monthVal) params.set("month", monthVal);

    if (rangeVal === "custom") {
        const fromVal = document.getElementById("stmtFromDate")?.value;
        const toVal = document.getElementById("stmtToDate")?.value;
        if (!fromVal || !toVal) {
            alert("Please select both From Date and To Date for a custom range.");
            return;
        }
        params.set("from_date", fromVal);
        params.set("to_date", toVal);
    }

    if (autoPrint) {
        params.set("print", "1");
    }

    window.open(`/statement?${params.toString()}`, "_blank");
}

document.addEventListener("DOMContentLoaded", () => {
    const yearSelect = document.getElementById("dashYearSelect");
    const monthSelect = document.getElementById("dashMonthSelect");
    const currencySelect = document.getElementById("dashCurrencySelect");
    const fxProviderSelect = document.getElementById("fxProviderSelect");
    const converterMyrInput = document.getElementById("converterMyrInput");
    const converterInrInput = document.getElementById("converterInrInput");
    const includeToggle = document.getElementById("includeConvertedToggle");
    const applyFxBtn = document.getElementById("saveFxRateBtn");
    const refreshFxBtn = document.getElementById("refreshFxRateBtn");
    const fxTrendsBtn = document.getElementById("fxTrendsBtn");
    const fxTrendsModal = document.getElementById("fxTrendsModal");
    const fxTrendsMaximizeBtn = document.getElementById("fxTrendsMaximizeBtn");
    const closeFxTrendsBtn = document.getElementById("closeFxTrendsBtn");
    const fxTrendRange = document.getElementById("fxTrendRange");
    const fxTrendCustomDates = document.getElementById("fxTrendCustomDates");
    const applyFxTrendDatesBtn = document.getElementById("applyFxTrendDatesBtn");
    const fxTrendCanvas = document.getElementById("fxTrendChart");
    const stmtRangeSelect = document.getElementById("stmtRangeSelect");
    const stmtCustomDates = document.getElementById("stmtCustomDates");
    const previewStmtBtn = document.getElementById("previewStatementBtn");
    const pdfStmtBtn = document.getElementById("downloadPdfStatementBtn");

    initializeStatementDatePicker("stmtFrom");
    initializeStatementDatePicker("stmtTo");

    if (stmtRangeSelect && stmtCustomDates) {
        stmtRangeSelect.addEventListener("change", () => {
            stmtCustomDates.classList.toggle("is-hidden", stmtRangeSelect.value !== "custom");
        });
    }
    
    if (previewStmtBtn) previewStmtBtn.addEventListener("click", () => openStatementReport(false));
    if (pdfStmtBtn) pdfStmtBtn.addEventListener("click", () => openStatementReport(true));

    const savedProvider = localStorage.getItem("fxRateProvider");
    if (fxProviderSelect && [...fxProviderSelect.options].some(option => option.value === savedProvider)) {
        fxProviderSelect.value = savedProvider;
    }

    yearSelect.addEventListener("change", () => {
        loadMasterDashboard(yearSelect.value, monthSelect.value);
    });

    monthSelect.addEventListener("change", () => {
        loadMasterDashboard(yearSelect.value, monthSelect.value);
    });

    const rerenderActiveCurrency = () => {
        if (lastDashboardData) {
            renderCurrencySection(lastDashboardData, currencySelect?.value || "MYR");
        }
    };

    if (currencySelect) currencySelect.addEventListener("change", rerenderActiveCurrency);
    if (converterMyrInput) {
        converterMyrInput.addEventListener("input", () => updateCurrencyConverter("MYR"));
    }
    if (converterInrInput) {
        converterInrInput.addEventListener("input", () => updateCurrencyConverter("INR"));
    }
    if (fxProviderSelect) {
        fxProviderSelect.addEventListener("change", () => {
            localStorage.setItem("fxRateProvider", fxProviderSelect.value);
            loadFxRate(true);
        });
    }
    if (includeToggle) includeToggle.addEventListener("change", rerenderActiveCurrency);
    if (applyFxBtn) applyFxBtn.addEventListener("click", saveManualFxRate);
    if (refreshFxBtn) refreshFxBtn.addEventListener("click", () => loadFxRate(true));
    if (fxTrendsBtn) fxTrendsBtn.addEventListener("click", openFxTrends);
    if (fxTrendsMaximizeBtn) {
        fxTrendsMaximizeBtn.addEventListener("click", () => {
            const isMaximized = document.querySelector(".fx-trends-dialog")
                ?.classList.contains("is-maximized");
            setFxTrendsMaximized(!isMaximized);
        });
    }
    if (closeFxTrendsBtn) closeFxTrendsBtn.addEventListener("click", closeFxTrends);
    if (fxTrendsModal) {
        fxTrendsModal.addEventListener("click", event => {
            if (event.target === fxTrendsModal) closeFxTrends();
        });
    }
    if (fxTrendRange && fxTrendCustomDates) {
        fxTrendRange.addEventListener("change", () => {
            const isCustom = fxTrendRange.value === "custom";
            fxTrendCustomDates.hidden = !isCustom;
            if (!isCustom) loadFxTrendHistory();
        });
    }
    if (applyFxTrendDatesBtn) applyFxTrendDatesBtn.addEventListener("click", loadFxTrendHistory);
    if (fxTrendCanvas) {
        fxTrendCanvas.addEventListener("pointermove", handleFxTrendPointerMove);
        fxTrendCanvas.addEventListener("pointerleave", clearFxTrendPointer);
    }
    window.addEventListener("resize", drawFxTrendChart);
    document.addEventListener("keydown", event => {
        if (event.key === "Escape" && fxTrendsModal && !fxTrendsModal.hidden) closeFxTrends();
    });

    loadFxRate(false);
    if (fxProviderSelect) {
        const otherProvider = fxProviderSelect.value === "frankfurter"
            ? "exchange_rate_api"
            : "frankfurter";
        collectOtherFxProvider(otherProvider);
    }
    loadMasterDashboard();
});

async function loadMasterDashboard(selectedYear = null, selectedMonth = null) {
    try {
        const params = new URLSearchParams();
        if (selectedYear) params.set("year", selectedYear);
        if (selectedMonth) params.set("month", selectedMonth);
        const url = params.toString() ? `/api/dashboard?${params.toString()}` : "/api/dashboard";

        const res = await fetch(url);
        const json = await res.json();

        if (json.status !== "success") {
            console.error("Dashboard error:", json.message);
            return;
        }

        const data = json.data;
        lastDashboardData = data;

        const yearSelect = document.getElementById("dashYearSelect");
        yearSelect.innerHTML = "";
        (data.available_years || [data.selected_year]).forEach(yr => {
            const opt = document.createElement("option");
            opt.value = yr;
            opt.textContent = yr;
            if (Number(yr) === Number(data.selected_year)) opt.selected = true;
            yearSelect.appendChild(opt);
        });

        const monthSelect = document.getElementById("dashMonthSelect");
        if (data.selected_month) {
            monthSelect.value = data.selected_month;
        }

        document.getElementById("currentMonthBadge").textContent = data.current_month;
        document.getElementById("activeFilePath").textContent = data.file_path.split("\\").slice(-2).join(" \\ ");

        const activeCurrency = document.getElementById("dashCurrencySelect")?.value || "MYR";
        renderCurrencySection(data, activeCurrency);

        // Row 5: Long-Term Assets, Loans & Property Taxes (always INR)
        // Card 1: Land Value (INR) -> Land Count & Total Acres live here
        document.getElementById("kpiLandValue").textContent = formatINR(data.total_land_cost_inr);
        document.getElementById("kpiLandMeta").innerHTML =
            `<strong>Land Properties: </strong> ${data.land_count || 0} · \n<strong>Total Land Owned: </strong>${parseFloat(data.total_land_acres || 0).toFixed(2)} Ac (${parseFloat(data.total_land_cents || 0).toFixed(0)}c)`;

        // Card 2: Active Loan Balance (INR) -> Principal & EMI count live here
        document.getElementById("kpiActiveDebt").textContent = formatINR(data.total_active_debt);
        document.getElementById("kpiOriginalDebt").innerHTML =
            `<strong>Total Debt Across Loans:</strong> ${formatINR(data.total_original_debt)} · \n<strong>Principal paid:</strong> ${formatINR(data.yearly_principal_paid || 0)} · \n<strong>EMI's Paid:</strong> ${data.yearly_payment_count || 0}`;

        // Card 3: Interest Paid in 2026 (INR) -> Pure interest + separate pre-closure charges line
        document.getElementById("kpiInterestYear").textContent = data.selected_year;
        document.getElementById("kpiYearlyInterestPaid").textContent = formatINR(data.yearly_interest_paid || 0);

        const totalCharges = parseFloat(data.yearly_total_charges || 0);
        const feeVal = parseFloat(data.yearly_foreclosure_fee || 0);
        const gstVal = parseFloat(data.yearly_foreclosure_gst || 0);
        const otherVal = parseFloat(data.yearly_other_charges || 0);

        const chargeBreakdown = totalCharges > 0
            ? ` (Fee: ${formatINR(feeVal)}, GST: ${formatINR(gstVal)}${otherVal !== 0 ? `, Other: ${formatINR(otherVal)}` : ""})`
            : "";

        document.getElementById("kpiYearlyInterestMeta").innerHTML =
            `<strong>Year:</strong> ${data.selected_year} · Pure interest only<br>` +
            `<strong>Pre-Closure Charges:</strong> ${formatINR(totalCharges)}${chargeBreakdown}`;


        // Card 4: Taxes Paid in 2026 (INR) -> Focused strictly on taxes
        document.getElementById("kpiTaxesPaid").textContent = formatINR(data.total_tax_paid_inr);
        const taxYear = String(data.selected_year || new Date().getFullYear());
        const yearTaxBreakdown = data.yearly_tax_type_totals?.[taxYear] || {};
        const taxEntries = Object.entries(yearTaxBreakdown);

        document.getElementById("kpiTaxMeta").innerHTML = taxEntries.length > 0
            ? `<strong>Year:</strong> ${taxYear}<br>` + taxEntries.map(([type, amt]) => `<strong>${type}:</strong> ${formatINR(amt)}`).join("<br>")
            : `<strong>Year:</strong> ${taxYear}<br>No taxes paid!!!`;

        renderDebtGauges(data.open_loans);
    } catch (err) {
        console.error("Failed to load Master Dashboard:", err);
    }
}

function renderCurrencySection(data, currency) {
    const isINR = currency === "INR";
    const includeConverted = document.getElementById("includeConvertedToggle")?.checked || false;
    const fmt = (v) => formatByCurrency(v, currency);
    const rate = currentFxRate > 0 ? currentFxRate : 22.54;

    document.querySelectorAll(".dash-curr-label").forEach(el => {
        el.textContent = includeConverted ? `${currency} · Combined` : currency;
    });

    // Base monthly & yearly figures
    let mIncome = isINR ? (data.monthly_income_inr || 0) : (data.monthly_income || 0);
    let mExpenses = isINR ? 0 : (data.monthly_expenses || 0);
    let yIncome = isINR ? (data.yearly_total_income_inr || 0) : (data.yearly_total_income || 0);
    let yExpenses = isINR ? 0 : (data.yearly_total_expenses || 0);

    // Add converted cross-currency amounts if toggle is checked
    if (includeConverted) {
        if (isINR) {
            mIncome = Math.round((mIncome + (data.monthly_income || 0) * rate) * 100) / 100;
            mExpenses = Math.round(((data.monthly_expenses || 0) * rate) * 100) / 100;
            yIncome = Math.round((yIncome + (data.yearly_total_income || 0) * rate) * 100) / 100;
            yExpenses = Math.round(((data.yearly_total_expenses || 0) * rate) * 100) / 100;
        } else {
            mIncome = Math.round((mIncome + (data.monthly_income_inr || 0) / rate) * 100) / 100;
            yIncome = Math.round((yIncome + (data.yearly_total_income_inr || 0) / rate) * 100) / 100;
        }
    }

    const mNet = Math.round((mIncome - mExpenses) * 100) / 100;
    const mSavingsRate = mIncome > 0 ? ((mNet / mIncome) * 100).toFixed(1) : "0.0";
    const yNet = Math.round((yIncome - yExpenses) * 100) / 100;

    // Build 12-month maps & rows (with conversion if checked)
    const monthsOrder = data.months_order || [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December"
    ];
    const yIncomeMap = {};
    const yExpensesMap = {};
    const yRows = [];
    let runningSav = 0;

    monthsOrder.forEach(m => {
        let incM = isINR ? (data.yearly_income_inr?.[m] || 0) : (data.yearly_income?.[m] || 0);
        let expM = isINR ? 0 : (data.yearly_expenses?.[m] || 0);

        if (includeConverted) {
            if (isINR) {
                incM = Math.round((incM + (data.yearly_income?.[m] || 0) * rate) * 100) / 100;
                expM = Math.round(((data.yearly_expenses?.[m] || 0) * rate) * 100) / 100;
            } else {
                incM = Math.round((incM + (data.yearly_income_inr?.[m] || 0) / rate) * 100) / 100;
            }
        }

        const netM = Math.round((incM - expM) * 100) / 100;
        runningSav = Math.round((runningSav + netM) * 100) / 100;

        yIncomeMap[m] = incM;
        yExpensesMap[m] = expM;
        yRows.push({
            month: m,
            earnings: incM,
            expenses: expM,
            net_savings: netM,
            running_savings: runningSav
        });
    });

    // Category totals (converted to INR if INR + toggle checked)
    const mCatTotals = {};
    const yCatTotals = {};
    if (!isINR || includeConverted) {
        const factor = isINR ? rate : 1;
        Object.entries(data.expense_categories || {}).forEach(([k, v]) => {
            mCatTotals[k] = Math.round(parseFloat(v || 0) * factor * 100) / 100;
        });
        Object.entries(data.yearly_expense_categories || {}).forEach(([k, v]) => {
            yCatTotals[k] = Math.round(parseFloat(v || 0) * factor * 100) / 100;
        });
    }

    // Populate 4 Cashflow KPI Cards
    document.getElementById("kpiIncome").textContent = fmt(mIncome);
    document.getElementById("kpiMonthSub").textContent = includeConverted
        ? `Combined MYR + INR in ${data.current_month}`
        : `Recorded in ${data.current_month}`;

    document.getElementById("kpiOutflow").textContent = fmt(mExpenses);
    document.getElementById("kpiOutflowSplit").textContent = (isINR && !includeConverted)
        ? `No separate INR daily expense sheet`
        : `Daily expenses in ${data.current_month}`;

    const netEl = document.getElementById("kpiNetCashflow");
    const savingsCard = document.getElementById("kpiSavingsCard");
    netEl.textContent = fmt(mNet);
    savingsCard.classList.toggle("kpi-deficit", mNet < 0);
    savingsCard.classList.toggle("kpi-savings", mNet >= 0);
    document.getElementById("kpiSavingsRate").textContent = `Savings Rate: ${mSavingsRate}%`;

    document.getElementById("kpiYearlyLabel").textContent = data.selected_year;
    const yrNetEl = document.getElementById("kpiYearlyNetSavings");
    const yrCard = document.getElementById("kpiYearlySavingsCard");
    yrNetEl.textContent = fmt(yNet);
    yrCard.classList.toggle("kpi-deficit", yNet < 0);
    yrCard.classList.toggle("kpi-savings", yNet >= 0);
    document.getElementById("kpiYearlySplit").textContent =
        `Earnings: ${fmt(yIncome)} | Expenses: ${fmt(yExpenses)}`;

    // Render Visualizations & Yearly Table
    renderCashflowStackedBar(data.current_month, mIncome, mExpenses, mNet, currency);
    renderYearlyCashflowStackedBar(data.selected_year, yIncome, yExpenses, yNet, currency);
    renderMonthCategoryBars(data.selected_month, mCatTotals, mExpenses, currency);
    renderYearCategoryBars(data.selected_year, yCatTotals, yExpenses, currency);
    renderYearlyComparisonChart(data.selected_year, yIncomeMap, yExpensesMap, currency);
    renderYearlySummaryTable(data.selected_year, data.selected_month, yRows, yIncome, yExpenses, yNet, currency);
}

function renderCashflowStackedBar(currentMonth, monthlyIncome, monthlyExpenses, netCashflow, currency) {
    const fmt = (v) => formatByCurrency(v, currency);
    document.getElementById("allocMonthLabel").textContent = currentMonth;
    const barContainer = document.getElementById("cashflowStackedBar");
    const legendContainer = document.getElementById("cashflowStackedLegend");

    const baseTotal = Math.max(monthlyIncome, monthlyExpenses, 1);
    const expPct = Math.min(Math.round((monthlyExpenses / baseTotal) * 100), 100);
    const savAmt = Math.max(netCashflow, 0);
    const savPct = Math.max(100 - expPct, 0);

    barContainer.innerHTML = `
        <div class="stack-segment seg-expenses" style="width: ${expPct}%;">${expPct > 8 ? expPct + "%" : ""}</div>
        <div class="stack-segment seg-savings" style="width: ${savPct}%;">${savPct > 8 ? savPct + "%" : ""}</div>
    `;

    legendContainer.innerHTML = `
        <div class="legend-item"><span class="legend-dot seg-expenses"></span> Monthly Expenses (${currency}): <strong>${fmt(monthlyExpenses)}</strong></div>
        <div class="legend-item"><span class="legend-dot seg-savings"></span> Monthly Net Savings (${currency}): <strong>${fmt(savAmt)}</strong></div>
    `;
}

function renderYearlyCashflowStackedBar(selectedYear, yearlyIncome, yearlyExpenses, yearlyNetSavings, currency) {
    const fmt = (v) => formatByCurrency(v, currency);
    document.getElementById("allocYearLabel").textContent = selectedYear;
    const barContainer = document.getElementById("yearlyCashflowStackedBar");
    const legendContainer = document.getElementById("yearlyCashflowStackedLegend");

    const baseTotal = Math.max(yearlyIncome, yearlyExpenses, 1);
    const expPct = Math.min(Math.round((yearlyExpenses / baseTotal) * 100), 100);
    const savAmt = Math.max(yearlyNetSavings, 0);
    const savPct = Math.max(100 - expPct, 0);

    barContainer.innerHTML = `
        <div class="stack-segment seg-expenses" style="width: ${expPct}%;">${expPct > 8 ? expPct + "%" : ""}</div>
        <div class="stack-segment seg-savings" style="width: ${savPct}%;">${savPct > 8 ? savPct + "%" : ""}</div>
    `;

    legendContainer.innerHTML = `
        <div class="legend-item"><span class="legend-dot seg-expenses"></span> Yearly Expenses (${currency}): <strong>${fmt(yearlyExpenses)}</strong></div>
        <div class="legend-item"><span class="legend-dot seg-savings"></span> Yearly Net Savings (${currency}): <strong>${fmt(savAmt)}</strong></div>
    `;
}

function renderMonthCategoryBars(monthName, categoryTotals, monthlyExpenses, currency) {
    const fmt = (v) => formatByCurrency(v, currency);
    document.getElementById("catBreakdownMonthLabel").textContent = monthName;
    const container = document.getElementById("monthCategoryBarsContainer");

    const entries = Object.entries(categoryTotals || {}).filter(([, val]) => parseFloat(val) > 0);
    if (entries.length === 0) {
        container.innerHTML = `<p style="color:#64748b;">No ${currency} expenses logged for ${monthName}.</p>`;
        return;
    }

    entries.sort((a, b) => parseFloat(b.at(1)) - parseFloat(a.at(1)));
    const total = Math.max(parseFloat(monthlyExpenses || 0), 1);

    container.innerHTML = "";
    entries.forEach(([cat, val]) => {
        const amt = parseFloat(val);
        const pct = Math.min(Math.round((amt / total) * 100), 100);
        const item = document.createElement("div");
        item.className = "debt-gauge-item";
        item.style.marginBottom = "10px";
        item.innerHTML = `
            <div class="debt-gauge-header">
                <strong>${cat}</strong>
                <span><strong>${fmt(amt)}</strong> (${pct}%)</span>
            </div>
            <div class="debt-gauge-track">
                <div class="debt-gauge-fill" style="width: ${pct}%; background: #2563eb;"></div>
            </div>
        `;
        container.appendChild(item);
    });
}

function renderYearCategoryBars(year, categoryTotals, yearlyExpenses, currency) {
    const fmt = (v) => formatByCurrency(v, currency);
    document.getElementById("catBreakdownYearLabel").textContent = year;
    const container = document.getElementById("yearCategoryBarsContainer");

    const entries = Object.entries(categoryTotals || {}).filter(([, val]) => parseFloat(val) > 0);
    if (entries.length === 0) {
        container.innerHTML = `<p style="color:#64748b;">No ${currency} expenses logged for ${year}.</p>`;
        return;
    }

    entries.sort((a, b) => parseFloat(b.at(1)) - parseFloat(a.at(1)));
    const total = Math.max(parseFloat(yearlyExpenses || 0), 1);

    container.innerHTML = "";
    entries.forEach(([cat, val]) => {
        const amt = parseFloat(val);
        const pct = Math.min(Math.round((amt / total) * 100), 100);
        const item = document.createElement("div");
        item.className = "debt-gauge-item";
        item.style.marginBottom = "10px";
        item.innerHTML = `
            <div class="debt-gauge-header">
                <strong>${cat}</strong>
                <span><strong>${fmt(amt)}</strong> (${pct}%)</span>
            </div>
            <div class="debt-gauge-track">
                <div class="debt-gauge-fill" style="width: ${pct}%; background: #0d9488;"></div>
            </div>
        `;
        container.appendChild(item);
    });
}

function renderYearlySummaryTable(selectedYear, selectedMonth, rows, yearlyTotalIncome, yearlyTotalExpenses, yearlyNetSavings, currency) {
    const fmt = (v) => formatByCurrency(v, currency);
    document.getElementById("yearlyTableYear").textContent = selectedYear;
    const tbody = document.getElementById("yearlySummaryBody");
    const tfoot = document.getElementById("yearlySummaryFoot");

    tbody.innerHTML = "";

    rows.forEach(r => {
        const isSelected = r.month === selectedMonth;
        const netColor = r.net_savings < 0 ? "#dc2626" : "#16a34a";
        const runColor = r.running_savings < 0 ? "#dc2626" : "#1d4ed8";

        const tr = document.createElement("tr");
        tr.style.borderBottom = "1px solid #e2e8f0";
        if (isSelected) {
            tr.style.background = "#eff6ff";
            tr.style.fontWeight = "600";
        }

        tr.innerHTML = `
            <td style="padding:10px;">${r.month}${isSelected ? " ◀" : ""}</td>
            <td style="padding:10px;">${fmt(r.earnings)}</td>
            <td style="padding:10px;">${fmt(r.expenses)}</td>
            <td style="padding:10px;color:${netColor};font-weight:600;">${fmt(r.net_savings)}</td>
            <td style="padding:10px;color:${runColor};font-weight:700;">${fmt(r.running_savings)}</td>
        `;
        tbody.appendChild(tr);
    });

    const totNetColor = yearlyNetSavings < 0 ? "#dc2626" : "#16a34a";
    tfoot.innerHTML = `
        <tr style="background:#f8fafc;border-top:2px solid #94a3b8;font-weight:700;">
            <td style="padding:11px;">${selectedYear} TOTAL (TALLY)</td>
            <td style="padding:11px;">${fmt(yearlyTotalIncome)}</td>
            <td style="padding:11px;">${fmt(yearlyTotalExpenses)}</td>
            <td style="padding:11px;color:${totNetColor};">${fmt(yearlyNetSavings)}</td>
            <td style="padding:11px;color:#1d4ed8;">${fmt(yearlyNetSavings)}</td>
        </tr>
    `;
}

function renderDebtGauges(openLoans) {
    const container = document.getElementById("debtGaugesContainer");
    if (!openLoans || openLoans.length === 0) {
        container.innerHTML = `<p style="color:#64748b;">No active open loans recorded.</p>`;
        return;
    }

    container.innerHTML = "";
    openLoans.forEach(loan => {
        const orig = parseFloat(loan.Loan_Amt || 0);
        const bal = parseFloat(loan.Bal_Principal ?? orig);
        const paidPrincipal = Math.max(orig - bal, 0);
        const paidPct = orig > 0 ? Math.min(Math.round((paidPrincipal / orig) * 100), 100) : 0;

        const item = document.createElement("div");
        item.className = "debt-gauge-item";
        item.innerHTML = `
            <div class="debt-gauge-header">
                <strong>${loan.Record_No} · ${loan.Loan_Type} (${loan.Lender})</strong>
                <span><strong>${paidPct}%</strong> Principal Paid With (${loan.EMIs_Paid || "0/1"} EMIs)</span>
            </div>
            <div class="debt-gauge-track">
                <div class="debt-gauge-fill" style="width: ${paidPct}%;"></div>
            </div>
            <div class="debt-gauge-meta">
                <span>Principal Amt Paid: ${formatINR(paidPrincipal)} , Interest Paid: ${formatINR(loan.Interest_Paid || 0)}</span>
                <span>Balance: <strong>${formatINR(bal)}</strong> / ${formatINR(orig)}</span>
            </div>
        `;
        container.appendChild(item);
    });
}

function draw3DBar(ctx, x, y, w, h, palette) {
    if (h <= 0.5) return;

    const depth = Math.min(6, Math.max(3, Math.round(w * 0.35)));
    const skewY = Math.round(depth * 0.65);

    // 1. Soft ground drop shadow
    ctx.save();
    ctx.fillStyle = "rgba(15, 23, 42, 0.08)";
    ctx.beginPath();
    ctx.ellipse(x + w / 2 + depth * 0.5, y + h + 2, w * 0.65, 3, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // 2. Right side 3D bevel face (darker shade)
    ctx.fillStyle = palette.side;
    ctx.beginPath();
    ctx.moveTo(x + w, y);
    ctx.lineTo(x + w + depth, y - skewY);
    ctx.lineTo(x + w + depth, y + h - skewY);
    ctx.lineTo(x + w, y + h);
    ctx.closePath();
    ctx.fill();

    // 3. Top 3D cap (lighter highlight shade)
    ctx.fillStyle = palette.top;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + depth, y - skewY);
    ctx.lineTo(x + w + depth, y - skewY);
    ctx.lineTo(x + w, y);
    ctx.closePath();
    ctx.fill();

    // 4. Front vertical gradient face
    const grad = ctx.createLinearGradient(x, y, x, y + h);
    grad.addColorStop(0, palette.frontTop);
    grad.addColorStop(1, palette.frontBottom);
    ctx.fillStyle = grad;
    ctx.fillRect(x, y, w, h);

    // 5. Crisp subtle highlight edge
    ctx.strokeStyle = "rgba(255, 255, 255, 0.35)";
    ctx.lineWidth = 0.8;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + w, y);
    ctx.stroke();
}

function renderYearlyComparisonChart(year, yearlyIncome, yearlyExpenses, currency = "MYR") {
    document.getElementById("yearlyChartYear").textContent = year;

    const canvas = document.getElementById("yearlyComparisonCanvas");
    const rect = canvas.parentElement.getBoundingClientRect();
    const width = Math.max(rect.width - 40, 480);
    const height = 310;
    canvas.width = width;
    canvas.height = height;

    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, width, height);

    const months = [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December"
    ];
    const shortMonths = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

    const incVals = months.map(m => parseFloat(yearlyIncome[m] || 0));
    const expVals = months.map(m => parseFloat(yearlyExpenses[m] || 0));

    // Refined Executive 3D Palettes (Ocean Teal for Earnings, Warm Terracotta for Expenses)
    const earningsPalette = {
        frontTop: "#0ea5e9",
        frontBottom: "#0369a1",
        top: "#7dd3fc",
        side: "#075985"
    };

    const expensesPalette = {
        frontTop: "#fb923c",
        frontBottom: "#c2410c",
        top: "#fed7aa",
        side: "#9a3412"
    };

    const padLeft = 84;
    const padRight = 28;
    const padTop = 38;
    const padBottom = 56;
    const chartW = width - padLeft - padRight;
    const chartH = height - padTop - padBottom;

    const rawMax = Math.max(...incVals, ...expVals, 1000);
    const maxVal = Math.ceil(rawMax / 4) * 4;
    const numberLocale = currency === "INR" ? "en-IN" : "en-MY";

    // Top-right 3D swatch legend with dynamic currency
    ctx.font = "600 12px Segoe UI, sans-serif";
    ctx.textAlign = "left";

    ctx.fillStyle = earningsPalette.frontTop;
    ctx.fillRect(width - 275, 10, 13, 13);
    ctx.fillStyle = "#334155";
    ctx.fillText(`Earnings (${currency})`, width - 256, 21);

    ctx.fillStyle = expensesPalette.frontTop;
    ctx.fillRect(width - 140, 10, 13, 13);
    ctx.fillStyle = "#334155";
    ctx.fillText(`Expenses (${currency})`, width - 121, 21);

    // Subtle 3D floor strip along X-axis
    ctx.fillStyle = "#f1f5f9";
    ctx.fillRect(padLeft, padTop + chartH, chartW, 5);

    // Axes lines
    ctx.strokeStyle = "#94a3b8";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padLeft, padTop);
    ctx.lineTo(padLeft, padTop + chartH);
    ctx.lineTo(padLeft + chartW, padTop + chartH);
    ctx.stroke();

    // Y-axis ticks & dashed gridlines
    ctx.fillStyle = "#64748b";
    ctx.font = "11px Segoe UI, sans-serif";
    ctx.textAlign = "right";
    for (let i = 0; i <= 4; i++) {
        const yVal = (maxVal / 4) * i;
        const yPos = padTop + chartH - (chartH * (i / 4));
        ctx.fillText(Math.round(yVal).toLocaleString(numberLocale), padLeft - 10, yPos + 4);
        if (i > 0) {
            ctx.save();
            ctx.setLineDash([4, 4]);
            ctx.strokeStyle = "#e2e8f0";
            ctx.beginPath();
            ctx.moveTo(padLeft, yPos);
            ctx.lineTo(padLeft + chartW, yPos);
            ctx.stroke();
            ctx.restore();
        }
    }

    // Dynamic Y-Axis Title
    ctx.save();
    ctx.translate(18, padTop + chartH / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.fillStyle = "#334155";
    ctx.font = "bold 12px Segoe UI, sans-serif";
    ctx.fillText(`Amount (${currency})`, 0, 0);
    ctx.restore();

    // X-Axis Title
    ctx.textAlign = "center";
    ctx.fillStyle = "#334155";
    ctx.font = "bold 12px Segoe UI, sans-serif";
    ctx.fillText(`Months (${year})`, padLeft + chartW / 2, height - 8);

    // Draw side-by-side 3D bars for each month
    const groupW = chartW / 12;
    const barW = Math.min(groupW * 0.30, 16);

    shortMonths.forEach((label, idx) => {
        const groupCenter = padLeft + groupW * idx + groupW / 2;

        // 3D Earnings bar (Ocean Teal)
        const incH = (incVals.at(idx) / maxVal) * chartH;
        draw3DBar(
            ctx,
            groupCenter - barW - 4,
            padTop + chartH - incH,
            barW,
            incH,
            earningsPalette
        );

        // 3D Expenses bar (Warm Terracotta)
        const expH = (expVals.at(idx) / maxVal) * chartH;
        draw3DBar(
            ctx,
            groupCenter + 4,
            padTop + chartH - expH,
            barW,
            expH,
            expensesPalette
        );

        // Month label
        ctx.fillStyle = "#334155";
        ctx.font = "600 11px Segoe UI, sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(label, groupCenter, padTop + chartH + 20);
    });
}
