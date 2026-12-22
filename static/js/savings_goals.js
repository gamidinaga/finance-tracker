document.addEventListener("DOMContentLoaded", () => {
    const goalForm = document.getElementById("goalForm");
    const goalFeedback = document.getElementById("goalFeedback");
    const browserNotificationKeyPrefix = "finance-tracker-loan-reminder:";
    const goalsList = document.getElementById("goalsList");
    const goalCount = document.getElementById("goalCount");
    const previousGoalButton = document.getElementById("previousGoalButton");
    const nextGoalButton = document.getElementById("nextGoalButton");
    const currentGoalActions = document.getElementById("currentGoalActions");
    const deleteCurrentGoalButton = document.getElementById("deleteCurrentGoalButton");
    const editCurrentGoalButton = document.getElementById("editCurrentGoalButton");
    const toggleCurrentGoalDetailsButton = document.getElementById("toggleCurrentGoalDetailsButton");
    const goalsById = new Map();
    const activeCelebrationOverlays = new Map();
    let currentGoalIndex = 0;

    window.addEventListener("pagehide", stopGoalCelebration);

    goalsList.addEventListener("pointerover", event => {
        const card = event.target.closest(".goal-card");
        const relatedTarget = event.relatedTarget;
        if (!card || (relatedTarget instanceof Node && card.contains(relatedTarget))) return;
        const goal = goalsById.get(card.dataset.goalId);
        const detailsPanel = card.querySelector(".goal-details-panel");
        if (goal && detailsPanel.hidden && getGoalCompletionState(goal).isComplete) {
            showGoalCelebration(card, goal);
        }
    });

    goalsList.addEventListener("pointerout", event => {
        const card = event.target.closest(".goal-card");
        const relatedTarget = event.relatedTarget;
        if (!card || (relatedTarget instanceof Node && card.contains(relatedTarget))) return;
        dismissGoalCelebration(card);
    });

    currentGoalActions.addEventListener("pointerout", event => {
        const card = getCurrentGoalCard();
        const relatedTarget = event.relatedTarget;
        if (!card || (relatedTarget instanceof Node && (
            card.contains(relatedTarget) || currentGoalActions.contains(relatedTarget)
        ))) return;
        dismissGoalCelebration(card);
    });

    previousGoalButton.addEventListener("click", () => navigateGoal(-1));
    nextGoalButton.addEventListener("click", () => navigateGoal(1));

    editCurrentGoalButton.addEventListener("click", () => {
        const card = getCurrentGoalCard();
        if (!card) return;
        const panel = card.querySelector(".goal-edit-panel");
        const expanded = panel.hidden;
        if (!expanded) card.querySelector(".goal-edit-form").reset();
        panel.hidden = !expanded;
        updateCurrentGoalActions();
    });

    toggleCurrentGoalDetailsButton.addEventListener("click", () => {
        const card = getCurrentGoalCard();
        if (!card) return;
        const details = card.querySelector(".goal-details-panel");
        details.hidden = !details.hidden;
        if (details.hidden) {
            const goal = goalsById.get(card.dataset.goalId);
            if (goal && getGoalCompletionState(goal).isComplete) {
                showGoalCelebration(card, goal);
            }
        } else {
            dismissGoalCelebration(card);
        }
        updateCurrentGoalActions();
    });

    deleteCurrentGoalButton.addEventListener("click", async () => {
        const card = getCurrentGoalCard();
        if (!card) return;
        const goalId = card.dataset.goalId;
        const goalName = card.querySelector("h3").textContent;
        if (!confirm(`Delete the "${goalName}" goal, contributions, and adjustments? This does not affect income or expense records.`)) {
            return;
        }
        try {
            await requestJson(`/api/savings-goals/${goalId}`, "DELETE");
            setGoalFeedback("Savings goal deleted.", "success");
            await loadGoals();
        } catch (error) {
            setGoalFeedback(error.message, "error");
        }
    });

    document.getElementById("enableNotificationsBtn").addEventListener("click", async () => {
        if (!("Notification" in window)) {
            setReminderStatus("This browser does not support desktop notifications.", true);
            return;
        }
        try {
            const permission = await Notification.requestPermission();
            if (permission === "granted") {
                setReminderStatus("Browser notifications enabled for this page.", false);
                loadLoanReminders();
            } else {
                setReminderStatus("Browser notification permission was not granted. Reminders remain visible here.", true);
            }
        } catch (error) {
            setReminderStatus(`Could not enable browser notifications: ${error.message}`, true);
        }
    });

    goalForm.addEventListener("submit", async event => {
        event.preventDefault();
        setGoalFeedback("Creating savings goal...", "");
        const payload = {
            name: document.getElementById("goalName").value,
            target_amount: document.getElementById("goalTarget").value,
            currency: document.getElementById("goalCurrency").value,
            target_date: document.getElementById("goalTargetDate").value
        };
        try {
            await requestJson("/api/savings-goals", "POST", payload);
            goalForm.reset();
            document.getElementById("goalCurrency").value = "MYR";
            setGoalFeedback("Savings goal created.", "success");
            await loadGoals();
        } catch (error) {
            setGoalFeedback(error.message, "error");
        }
    });

    document.getElementById("goalsList").addEventListener("change", event => {
        const actionSelect = event.target.closest(".transaction-action");
        if (!actionSelect) return;
        updateTransactionForm(actionSelect.closest(".transaction-form"));
    });

    document.getElementById("goalsList").addEventListener("submit", async event => {
        const editForm = event.target.closest(".goal-edit-form");
        if (editForm) {
            event.preventDefault();
            const formData = new FormData(editForm);
            const payload = {
                name: formData.get("name"),
                target_amount: formData.get("target_amount"),
                currency: editForm.querySelector('[name="currency"]').value,
                target_date: formData.get("target_date")
            };
            setGoalFeedback("Updating savings goal...", "");
            try {
                await requestJson(`/api/savings-goals/${editForm.dataset.goalId}`, "PUT", payload);
                setGoalFeedback("Savings goal updated.", "success");
                await loadGoals();
            } catch (error) {
                setGoalFeedback(error.message, "error");
            }
            return;
        }

        const form = event.target.closest(".transaction-form");
        if (!form) return;
        event.preventDefault();
        const goalId = form.dataset.goalId;
        const formData = new FormData(form);
        const isDebit = formData.get("action") === "debit";
        try {
            const payload = {
                amount: isDebit
                    ? String(-Math.abs(Number(formData.get("amount"))))
                    : formData.get("amount"),
                date: formData.get("date")
            };
            const endpoint = isDebit
                ? `/api/savings-goals/${goalId}/adjustments`
                : `/api/savings-goals/${goalId}/contributions`;
            if (isDebit) {
                payload.reason = formData.get("source_reason");
            } else {
                payload.source = formData.get("source_reason");
                payload.note = formData.get("note");
            }
            await requestJson(endpoint, "POST", payload);
            setGoalFeedback(
                isDebit
                    ? "Debit recorded; original contribution records are unchanged."
                    : "Credit recorded.",
                "success"
            );
            await loadGoals();
        } catch (error) {
            setGoalFeedback(error.message, "error");
        }
    });

    loadGoals();
    loadLoanReminders();

    async function requestJson(url, method = "GET", payload) {
        const options = { method, headers: {} };
        if (payload !== undefined) {
            options.headers["Content-Type"] = "application/json";
            options.body = JSON.stringify(payload);
        }
        const response = await fetch(url, options);
        const data = await response.json();
        if (!response.ok || data.status !== "success") {
            throw new Error(data.message || `Request failed (${response.status}).`);
        }
        return data;
    }

    async function loadGoals() {
        const empty = document.getElementById("goalsEmpty");
        const selectedCard = goalsList.querySelector(".goal-card:not([hidden])");
        const selectedGoalId = selectedCard ? selectedCard.dataset.goalId : null;
        stopGoalCelebration();
        goalsList.innerHTML = "";
        try {
            const data = await requestJson("/api/savings-goals");
            const goals = data.data;
            goalsById.clear();
            goals.forEach(goal => goalsById.set(String(goal.id), goal));
            const selectedIndex = goals.findIndex(goal => String(goal.id) === selectedGoalId);
            currentGoalIndex = selectedIndex >= 0
                ? selectedIndex
                : Math.min(currentGoalIndex, Math.max(goals.length - 1, 0));
            empty.classList.toggle("hidden", goals.length > 0);
            goalsList.innerHTML = goals.map(renderGoalCard).join("");
            goalsList.querySelectorAll('input[type="date"]').forEach(input => {
                if (!input.value) input.value = localToday();
            });
            updateGoalNavigation();
            goalsList.querySelectorAll(".goal-card").forEach(card => {
                const goal = goalsById.get(card.dataset.goalId);
                if (goal && getGoalCompletionState(goal).isComplete && card.matches(":hover")) {
                    showGoalCelebration(card, goal);
                }
            });
        } catch (error) {
            empty.classList.remove("hidden");
            empty.textContent = `Could not load savings goals: ${error.message}`;
        }
    }

    function updateGoalNavigation() {
        const cards = Array.from(goalsList.querySelectorAll(".goal-card"));
        if (cards.length) {
            currentGoalIndex = Math.min(Math.max(currentGoalIndex, 0), cards.length - 1);
            cards.forEach((card, index) => {
                card.hidden = index !== currentGoalIndex;
            });
            goalCount.textContent = `Goal ${currentGoalIndex + 1} of ${cards.length}`;
        } else {
            goalCount.textContent = "No goals";
        }
        previousGoalButton.disabled = cards.length === 0 || currentGoalIndex === 0;
        nextGoalButton.disabled = cards.length === 0 || currentGoalIndex === cards.length - 1;
        updateCurrentGoalActions(cards[currentGoalIndex] || null);
    }

    function navigateGoal(offset) {
        const goalTotal = goalsList.querySelectorAll(".goal-card").length;
        if (!goalTotal) return;
        currentGoalIndex = Math.min(Math.max(currentGoalIndex + offset, 0), goalTotal - 1);
        updateGoalNavigation();
    }

    function getCurrentGoalCard() {
        return goalsList.querySelector(".goal-card:not([hidden])");
    }

    function updateCurrentGoalActions(card = getCurrentGoalCard()) {
        currentGoalActions.hidden = !card;
        const hasCurrentGoal = Boolean(card);
        deleteCurrentGoalButton.disabled = !hasCurrentGoal;
        editCurrentGoalButton.disabled = !hasCurrentGoal;
        toggleCurrentGoalDetailsButton.disabled = !hasCurrentGoal;
        if (!card) return;

        const editPanel = card.querySelector(".goal-edit-panel");
        const detailsPanel = card.querySelector(".goal-details-panel");
        editCurrentGoalButton.textContent = editPanel.hidden ? "Edit" : "Cancel edit";
        editCurrentGoalButton.setAttribute("aria-expanded", String(!editPanel.hidden));
        editCurrentGoalButton.setAttribute("aria-controls", editPanel.id);
        toggleCurrentGoalDetailsButton.textContent = detailsPanel.hidden ? "Show details" : "Hide details";
        toggleCurrentGoalDetailsButton.setAttribute("aria-expanded", String(!detailsPanel.hidden));
        toggleCurrentGoalDetailsButton.setAttribute("aria-controls", detailsPanel.id);
    }

    function renderGoalCard(goal) {
        const currency = goal.currency;
        const paletteIndex = (Number(goal.id) - 1) % 5;
        const completion = getGoalCompletionState(goal);
        const progressPct = Math.min(100, Math.max(0, Number(goal.progress_pct) || 0));
        const progressStatusClass = completion.isOverTarget
            ? "goal-progress-track-over"
            : completion.isExact ? "goal-progress-track-exact" : "";
        const progressLabel = completion.isOverTarget
            ? `${progressPct}% complete - ${formatCurrency(completion.surplusCents / 100, currency)} over target`
            : completion.isExact ? `${progressPct}% complete - Target reached` : `${progressPct}% complete`;
        const achievementMessage = completion.isOverTarget
            ? `<div class="goal-achievement goal-achievement-over" role="status" aria-live="polite">
                    <span class="goal-achievement-label">Target exceeded</span>
                    <span>Outstanding! You've saved ${escapeHtml(formatCurrency(completion.surplusCents / 100, currency))} more than your target.</span>
                </div>`
            : completion.isExact
                ? '<div class="goal-achievement goal-achievement-exact" role="status" aria-live="polite"><span class="goal-achievement-label">Goal reached</span><span>Fantastic work! You reached your savings target exactly.</span></div>'
                : "";
        const activity = [
            ...goal.contributions.map(item => ({
                ...item,
                type: "Contribution",
            })),
            ...(goal.adjustments || []).map(item => ({
                ...item,
                type: "Adjustment",
            }))
        ].sort((left, right) => right.date.localeCompare(left.date) || right.id - left.id);
        const activityRows = activity.length
            ? activity.map(item => {
                const isCredit = Number(item.amount) > 0;
                const source = item.type === "Contribution"
                    ? item.source || "Not specified"
                    : item.reason;
                const note = item.type === "Contribution" ? item.note || "—" : "—";
                return `<tr>
                    <td>${escapeHtml(item.date)}</td>
                    <td class="${isCredit ? "activity-credit" : "activity-debit"}">${isCredit ? "Credit" : "Debit"}</td>
                    <td>${formatCurrency(item.amount, currency)}</td>
                    <td>${escapeHtml(source)}</td>
                    <td>${escapeHtml(note)}</td>
                </tr>`;
            }).join("")
            : '<tr><td colspan="5">No contributions or adjustments recorded yet.</td></tr>';
        return `
            <article class="goal-card" data-goal-id="${goal.id}">
                ${achievementMessage}
                <div class="goal-card-header">
                    <div class="goal-title-panel goal-palette-${paletteIndex}">
                        <div class="goal-title-line">
                            <svg class="goal-heading-icon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                                <circle cx="12" cy="12" r="8.5"></circle>
                                <circle cx="12" cy="12" r="4.5"></circle>
                                <circle cx="12" cy="12" r="1"></circle>
                                <path d="M12 12 20.5 3.5M16 3.5h4.5V8"></path>
                            </svg>
                            <h3>${escapeHtml(goal.name)}</h3>
                        </div>
                        <span class="feature-note">${goal.target_date ? `Target date: ${escapeHtml(goal.target_date)}` : "No target date set"}</span>
                    </div>
                </div>
                <div class="goal-edit-panel" id="goal-edit-${goal.id}" hidden>
                    <form class="goal-edit-form" data-goal-id="${goal.id}">
                        <div class="goal-edit-fields">
                            <label>Goal name
                                <input name="name" type="text" maxlength="120" value="${escapeHtml(goal.name)}" required>
                            </label>
                            <label>Target amount
                                <input name="target_amount" type="number" min="0.01" step="0.01" value="${Number(goal.target_amount).toFixed(2)}" required>
                            </label>
                            <label>Currency
                                <select name="currency" ${activity.length ? "disabled" : ""}>
                                    <option value="MYR" ${currency === "MYR" ? "selected" : ""}>MYR (RM)</option>
                                    <option value="INR" ${currency === "INR" ? "selected" : ""}>INR (₹)</option>
                                </select>
                            </label>
                            <label>Target date (optional)
                                <input name="target_date" type="date" value="${escapeHtml(goal.target_date || "")}">
                            </label>
                        </div>
                        ${activity.length ? '<p class="feature-note goal-currency-note">Currency cannot be changed after credits or debits are recorded.</p>' : ""}
                        <div class="goal-edit-actions">
                            <button type="submit" class="btn btn-primary">Save changes</button>
                        </div>
                    </form>
                </div>
                <div class="goal-amounts">
                    <span>Saved <strong>${formatCurrency(goal.saved_amount, currency)}</strong></span>
                    <span>Target <strong>${formatCurrency(goal.target_amount, currency)}</strong></span>
                    <span>Remaining <strong>${formatCurrency(goal.remaining_amount, currency)}</strong></span>
                </div>
                <div class="goal-progress-track ${progressStatusClass}" role="progressbar" aria-label="${escapeHtml(goal.name)} progress" aria-valuenow="${progressPct}" aria-valuemin="0" aria-valuemax="100" aria-valuetext="${escapeHtml(progressLabel)}">
                    <div class="goal-progress-fill" style="width:${progressPct}%"></div>
                    <span class="goal-progress-endpoint" aria-hidden="true"></span>
                </div>
                <div class="goal-progress-label">${escapeHtml(progressLabel)}</div>
                <div class="goal-details-panel" id="goal-details-${goal.id}" hidden>
                    <form class="transaction-form" data-goal-id="${goal.id}">
                        <label>Action
                            <select name="action" class="transaction-action">
                                <option value="credit" selected>Credit</option>
                                <option value="debit">Debit</option>
                            </select>
                        </label>
                        <label>Amount (${currency})
                            <input name="amount" type="number" min="0.01" step="0.01" required>
                        </label>
                        <label>Date
                            <input name="date" type="date" required>
                        </label>
                        <label>
                            <span class="transaction-source-label">Source</span>
                            <input name="source_reason" type="text" maxlength="120" placeholder="e.g. Salary, bonus, transfer" required>
                        </label>
                        <label class="transaction-note">Note (optional)
                            <input name="note" type="text" maxlength="300">
                        </label>
                        <button class="btn btn-primary" type="submit">Add Credit</button>
                    </form>
                    <p class="feature-note transaction-help">Choose Credit to add savings or Debit to withdraw. Enter a positive amount; include a source or reason.</p>
                    <details class="activity-details">
                        <summary>View full activity (${activity.length})</summary>
                        <div class="table-wrapper">
                            <table>
                                <thead>
                                    <tr>
                                        <th>Date</th>
                                        <th>Action</th>
                                        <th>Amount</th>
                                        <th>Source / Reason</th>
                                        <th>Note</th>
                                    </tr>
                                </thead>
                                <tbody>${activityRows}</tbody>
                            </table>
                        </div>
                    </details>
                </div>
            </article>`;
    }

    function getGoalCompletionState(goal) {
        const savedCents = Math.round(Number(goal.saved_amount) * 100);
        const targetCents = Math.round(Number(goal.target_amount) * 100);
        const surplusCents = savedCents - targetCents;
        return {
            isComplete: surplusCents >= 0,
            isExact: surplusCents === 0,
            isOverTarget: surplusCents > 0,
            surplusCents
        };
    }

    function updateTransactionForm(form) {
        const isDebit = form.querySelector('[name="action"]').value === "debit";
        const sourceReason = form.querySelector('[name="source_reason"]');
        form.querySelector(".transaction-source-label").textContent = isDebit ? "Reason" : "Source";
        sourceReason.placeholder = isDebit ? "e.g. Emergency expense" : "e.g. Salary, bonus, transfer";
        sourceReason.maxLength = isDebit ? 300 : 120;
        form.querySelector(".transaction-note").classList.toggle("hidden", isDebit);
        form.querySelector('button[type="submit"]').textContent = isDebit ? "Record Debit" : "Add Credit";
    }

    async function loadLoanReminders() {
        const body = document.getElementById("loanRemindersBody");
        const config = document.getElementById("loanReminderConfig");
        body.innerHTML = "";
        config.classList.add("hidden");
        setReminderStatus("Loading loan reminders...", false);
        try {
            const result = await requestJson("/api/loan-reminders?lead_days=7");
            const data = result.data;
            if (data.reminders.length) {
                body.innerHTML = data.reminders.map(renderReminder).join("");
                showBrowserNotifications(data.reminders);
                setReminderStatus(
                    `${data.reminders.length} payment${data.reminders.length === 1 ? "" : "s"} overdue or due within seven days.`,
                    false
                );
            } else {
                body.innerHTML = '<tr><td colspan="7">No payments are overdue or due within the next seven days.</td></tr>';
                setReminderStatus("No upcoming loan payments in the reminder window.", false);
            }
            if (data.needs_attention.length) {
                config.innerHTML = `<strong>${data.needs_attention.length} loan(s) need attention.</strong> Update the indicated schedule fields on the <a href="/loans">Loans page</a>.<ul>${data.needs_attention.map(loan => `<li>${escapeHtml(loan.record_no)} — ${escapeHtml(loan.lender)}: ${escapeHtml(loan.reason)}</li>`).join("")}</ul>`;
                config.classList.remove("hidden");
            }
        } catch (error) {
            body.innerHTML = `<tr><td colspan="7">Could not load reminders: ${escapeHtml(error.message)}</td></tr>`;
            setReminderStatus("Loan reminders could not be loaded.", true);
        }
    }

    function renderReminder(reminder) {
        let dueStatus;
        let dueClass = "";
        if (reminder.days_until_due < 0) {
            dueStatus = `Overdue by ${Math.abs(reminder.days_until_due)} day(s)`;
            dueClass = "reminder-overdue";
        } else if (reminder.days_until_due === 0) {
            dueStatus = "Due today";
            dueClass = "reminder-due-soon";
        } else {
            dueStatus = `Due in ${reminder.days_until_due} day(s)`;
            dueClass = "reminder-due-soon";
        }
        return `<tr>
            <td>${escapeHtml(reminder.record_no)} · ${escapeHtml(reminder.loan_type)}</td>
            <td>${escapeHtml(reminder.lender)}</td>
            <td>${escapeHtml(reminder.payment_type)}</td>
            <td>${reminder.emi_amount > 0 ? formatCurrency(reminder.emi_amount, "INR") : "— (bullet loan)"}</td>
            <td>${escapeHtml(reminder.last_paid)}</td>
            <td>${escapeHtml(reminder.due_date)}</td>
            <td class="${dueClass}">${dueStatus}</td>
        </tr>`;
    }

    function showBrowserNotifications(reminders) {
        if (!("Notification" in window) || Notification.permission !== "granted") return;
        reminders.forEach(reminder => {
            const key = `${browserNotificationKeyPrefix}${reminder.record_no}:${reminder.due_date}`;
            if (localStorage.getItem(key)) return;
            let timing = reminder.days_until_due < 0
                ? `Overdue by ${Math.abs(reminder.days_until_due)} day(s)`
                : reminder.days_until_due === 0
                    ? "Due today"
                    : `Due in ${reminder.days_until_due} day(s)`;
            new Notification(`Loan payment reminder: ${reminder.record_no}`, {
                body: `${reminder.loan_type} - ${reminder.lender}\n${timing} (${reminder.due_date})`,
                tag: key
            });
            localStorage.setItem(key, "shown");
        });
    }

    function setGoalFeedback(message, kind) {
        goalFeedback.textContent = message;
        goalFeedback.className = `feedback ${kind}`;
    }

    function showGoalCelebration(goalCard, goal) {
        if (goalCard.querySelector(".goal-celebration-overlay")) return;
        const completion = getGoalCompletionState(goal);
        const detail = completion.isOverTarget
            ? `You exceeded your target by ${formatCurrency(completion.surplusCents / 100, goal.currency)}.`
            : "You reached your savings goal!";
        const colors = ["#16a34a", "#f59e0b", "#3b82f6", "#ec4899", "#8b5cf6", "#f97316"];
        const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        const overlay = document.createElement("div");
        overlay.className = "goal-celebration-overlay";
        overlay.setAttribute("role", "status");
        overlay.setAttribute("aria-live", "polite");

        const messageElement = document.createElement("div");
        messageElement.className = "goal-celebration-message";
        const titleElement = document.createElement("span");
        titleElement.className = "goal-celebration-title";
        titleElement.textContent = "Congratulations!";
        const goalNameElement = document.createElement("strong");
        goalNameElement.className = "goal-celebration-goal-name";
        goalNameElement.textContent = goal.name;
        const detailElement = document.createElement("span");
        detailElement.className = "goal-celebration-detail";
        detailElement.textContent = detail;
        messageElement.append(titleElement, goalNameElement, detailElement);
        overlay.appendChild(messageElement);

        const radiusX = Math.max(goalCard.clientWidth * 0.42, 100);
        const radiusY = Math.max(goalCard.clientHeight * 0.4, 60);
        for (let index = 0; index < (reducedMotion ? 0 : 64); index += 1) {
            const particle = document.createElement("span");
            particle.className = "goal-celebration-particle";
            if (Math.random() < 0.25) particle.classList.add("is-round");
            particle.style.setProperty("--particle-color", colors[index % colors.length]);
            particle.style.setProperty("--burst-x", `${(Math.random() * 2 - 1) * radiusX}px`);
            particle.style.setProperty("--burst-y", `${(Math.random() * 2 - 1) * radiusY}px`);
            particle.style.setProperty("--burst-z", `${Math.random() * 180 - 90}px`);
            particle.style.setProperty("--burst-rotate-x", `${Math.random() * 720 - 360}deg`);
            particle.style.setProperty("--burst-rotate-y", `${Math.random() * 720 - 360}deg`);
            particle.style.setProperty("--burst-rotation", `${Math.random() * 720 - 360}deg`);
            particle.style.animationDelay = `${Math.random() * 5000}ms`;
            overlay.appendChild(particle);
        }

        const dismissCelebration = () => {
            overlay.remove();
            activeCelebrationOverlays.delete(overlay);
        };
        activeCelebrationOverlays.set(overlay, dismissCelebration);
        goalCard.appendChild(overlay);
    }

    function dismissGoalCelebration(goalCard) {
        const overlay = goalCard.querySelector(".goal-celebration-overlay");
        const dismissCelebration = activeCelebrationOverlays.get(overlay);
        if (dismissCelebration) dismissCelebration();
    }

    function stopGoalCelebration() {
        activeCelebrationOverlays.forEach((dismissCelebration, overlay) => {
            dismissCelebration();
        });
        activeCelebrationOverlays.clear();
    }

    function setReminderStatus(message, isError) {
        const status = document.getElementById("reminderStatus");
        status.textContent = message;
        status.className = `feature-status${isError ? " feedback error" : ""}`;
    }

    function formatCurrency(amount, currency) {
        const locale = currency === "INR" ? "en-IN" : "en-MY";
        return new Intl.NumberFormat(locale, {
            style: "currency",
            currency,
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        }).format(Number(amount) || 0);
    }

    function localToday() {
        const now = new Date();
        now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
        return now.toISOString().slice(0, 10);
    }

    function escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[character]);
    }
});
