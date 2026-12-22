document.addEventListener("DOMContentLoaded", () => {
    const yearSelect = document.getElementById("agricultureYearSelect");
    const seasonSelect = document.getElementById("agricultureSeasonSelect");
    const currentTitle = document.getElementById("agricultureTitle");
    const currentSubtitle = document.getElementById("agricultureCurrentSubtitle");
    const currentStatus = document.getElementById("agricultureCurrentStatus");
    const recordsTitle = document.getElementById("agricultureRecordsTitle");
    const landForm = document.getElementById("agricultureLandForm");
    const landsTableBody = document.getElementById("agricultureLandsTableBody");
    const landFeedback = document.getElementById("agricultureLandFeedback");
    const editIdInput = document.getElementById("agricultureLandEditId");
    const saveButton = document.getElementById("agricultureLandSaveButton");
    const cancelButton = document.getElementById("agricultureLandCancelButton");
    const activityForm = document.getElementById("agricultureActivityForm");
    const activityDate = document.getElementById("agricultureActivityDate");
    const activityLandSelect = document.getElementById("agricultureActivityLand");
    const activityFeedback = document.getElementById("agricultureActivityFeedback");
    const activitySaveButton = document.getElementById("agricultureActivitySaveButton");
    const activitiesTableBody = document.getElementById("agricultureActivitiesTableBody");
    const settlementSeason = document.getElementById("agricultureSettlementSeason");
    const annualSummaryDialog = document.getElementById("agricultureYearSummaryDialog");
    const annualSummaryFeedback = document.getElementById("agricultureYearSummaryFeedback");
    const annualSeasonTableBody = document.getElementById("agricultureYearSeasonTableBody");
    const annualSeasonTableFooter = document.getElementById("agricultureYearSeasonTableFooter");
    const annualLandTableBody = document.getElementById("agricultureYearLandTableBody");
    const annualLandTableFooter = document.getElementById("agricultureYearLandTableFooter");
    const annualChart = document.getElementById("agricultureYearChart");
    const harvestForm = document.getElementById("agricultureHarvestForm");
    const harvestDate = document.getElementById("agricultureHarvestDate");
    const harvestLandSelect = document.getElementById("agricultureHarvestLand");
    const harvestUnitType = document.getElementById("agricultureHarvestUnitType");
    const harvestUnitSize = document.getElementById("agricultureHarvestUnitSize");
    const harvestUnitSizeField = document.getElementById("agricultureHarvestUnitSizeField");
    const harvestQuantity = document.getElementById("agricultureHarvestQuantity");
    const harvestRate = document.getElementById("agricultureHarvestRate");
    const harvestGrossPreview = document.getElementById("agricultureHarvestGrossPreview");
    const harvestFeedback = document.getElementById("agricultureHarvestFeedback");
    const harvestSaveButton = document.getElementById("agricultureHarvestSaveButton");
    const harvestTableBody = document.getElementById("agricultureHarvestTableBody");
    const landSummaryBody = document.getElementById("agricultureLandSummaryBody");
    const landSummaryFooter = document.getElementById("agricultureLandSummaryFooter");
    const landsById = new Map();
    let activityRequestSequence = 0;
    let settlementRequestSequence = 0;
    let annualSummaryRequestSequence = 0;

    const seasonNames = {
        kharif: "Kharif",
        rabi: "Rabi",
        zaid: "Zaid"
    };
    const seasonLabels = {
        kharif: "Kharif (Monsoon)",
        rabi: "Rabi (Winter)",
        zaid: "Zaid (Summer)"
    };
    const displaySeasonName = season => seasonLabels[String(season).toLowerCase()] || season;

    const detectCurrentIndianSeason = () => {
        const now = new Date();
        const month = now.getMonth() + 1; // 1 = Jan ... 12 = Dec
        const year = now.getFullYear();

        let seasonKey = "rabi";
        let windowLabel = "Nov – Mar";
        let seasonYearLabel = String(year);

        if (month >= 6 && month <= 10) {
            seasonKey = "kharif";
            windowLabel = "Jun – Oct";
        } else if (month >= 4 && month <= 5) {
            seasonKey = "zaid";
            windowLabel = "Apr – May";
        } else {
            // Rabi spans Nov–Dec of the starting year into Jan–Mar of the next year
            seasonKey = "rabi";
            windowLabel = "Nov – Mar";
            seasonYearLabel = month >= 11 ? `${year}–${year + 1}` : `${year - 1}–${year}`;
        }

        if (currentTitle) {
            currentTitle.textContent = `${displaySeasonName(seasonKey)} ${seasonYearLabel}`;
        }
        if (currentSubtitle) {
            currentSubtitle.textContent = `Active Indian cropping window (${windowLabel}) · All agriculture lands.`;
        }
        if (currentStatus) {
            currentStatus.textContent = "Status: Active (Auto-detected)";
            currentStatus.classList.add("is-active");
        }
    };

    detectCurrentIndianSeason();


    const request = async (url, options = {}) => {
        const response = await fetch(url, options);
        const result = await response.json();
        if (!response.ok || result.status !== "success") {
            throw new Error(result.message || "The agriculture request failed.");
        }
        return result;
    };

    const setFeedback = (element, message, isError = false) => {
        element.textContent = message;
        element.classList.toggle("error", isError);
    };

    const appendMessageRow = (tbody, message, colSpan = 6) => {
        tbody.replaceChildren();
        const row = document.createElement("tr");
        const cell = document.createElement("td");
        cell.colSpan = colSpan;
        cell.className = "agriculture-empty-state";
        cell.textContent = message;
        row.appendChild(cell);
        tbody.appendChild(row);
    };

    const renderLandOptions = (select, lands, saveButton) => {
        select.replaceChildren();
        const placeholder = document.createElement("option");
        placeholder.value = "";
        placeholder.disabled = true;
        placeholder.selected = true;
        placeholder.textContent = lands.length ? "Select a land" : "Add a land in Section 2 first";
        select.appendChild(placeholder);
        select.disabled = lands.length === 0;
        saveButton.disabled = lands.length === 0;

        lands.forEach(land => {
            const option = document.createElement("option");
            option.value = land.id;
            option.textContent = `${land.land_id} - ${land.name}`;
            select.appendChild(option);
        });
    };

    const renderLands = (lands) => {
        landsById.clear();
        lands.forEach(land => landsById.set(String(land.id), land));
        landsTableBody.replaceChildren();
        renderLandOptions(activityLandSelect, lands, activitySaveButton);
        renderLandOptions(harvestLandSelect, lands, harvestSaveButton);

        if (lands.length === 0) {
            appendMessageRow(landsTableBody, "No agriculture lands added yet.");
            return;
        }

        lands.forEach(land => {
            const row = document.createElement("tr");
            const values = [
                land.land_id,
                land.name,
                land.acquisition_type,
                Number(land.area_acres).toLocaleString("en-IN", {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2
                }),
                land.location || "—"
            ];

            values.forEach(value => {
                const cell = document.createElement("td");
                cell.textContent = value;
                row.appendChild(cell);
            });

            const actionsCell = document.createElement("td");
            const actions = document.createElement("div");
            actions.className = "agriculture-land-actions";
            [
                ["edit", "Edit", "agriculture-land-edit"],
                ["delete", "Delete", "agriculture-land-delete"]
            ].forEach(([action, label, className]) => {
                const button = document.createElement("button");
                button.type = "button";
                button.dataset.action = action;
                button.dataset.landId = land.id;
                button.className = className;
                button.textContent = label;
                actions.appendChild(button);
            });
            actionsCell.appendChild(actions);
            row.appendChild(actionsCell);
            landsTableBody.appendChild(row);
        });
    };

    const renderActivities = (activities) => {
        activitiesTableBody.replaceChildren();
        if (activities.length === 0) {
            const seasonName = seasonNames[seasonSelect.value];
            appendMessageRow(
                activitiesTableBody,
                `No records are saved for ${displaySeasonName(seasonName)} ${yearSelect.value} yet.`
            );
            return;
        }

        activities.forEach(activity => {
            const amount = Number(activity.amount_inr).toLocaleString("en-IN", {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2
            });
            const row = document.createElement("tr");
            const values = [
                activity.date,
                `${activity.land_code} - ${activity.land_name}`,
                activity.type,
                activity.details,
                activity.type === "Expense" ? amount : "—",
                activity.type === "Earning" ? amount : "—"
            ];
            values.forEach(value => {
                const cell = document.createElement("td");
                cell.textContent = value;
                row.appendChild(cell);
            });
            activitiesTableBody.appendChild(row);
        });
    };

    const formatINR = (value) => `₹${Number(value || 0).toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    })}`;

    const formatNumber = (value) => Number(value || 0).toLocaleString("en-IN", {
        minimumFractionDigits: 0,
        maximumFractionDigits: 2
    });

    const renderHarvestSales = (sales) => {
        harvestTableBody.replaceChildren();
        if (sales.length === 0) {
            appendMessageRow(harvestTableBody, "No harvest sales saved for this season yet.", 8);
            return;
        }

        sales.forEach(sale => {
            const row = document.createElement("tr");
            const quantityLabel = `${sale.quantity} ${sale.unit_type}${sale.quantity === 1 ? "" : "s"}`;
            const unitSizeLabel = sale.unit_size_kg === null
                ? "—"
                : `${formatNumber(sale.unit_size_kg)} kg/${sale.unit_type.toLowerCase()}`;
            const yieldLabel = sale.total_yield_kg === null
                ? "—"
                : `${formatNumber(sale.total_yield_kg)} kg`;
            const values = [
                sale.date,
                `${sale.land_code} - ${sale.land_name}`,
                sale.crop_name,
                quantityLabel,
                unitSizeLabel,
                yieldLabel,
                `${formatINR(sale.rate_per_unit)} / ${sale.unit_type.toLowerCase()}`,
                formatINR(sale.gross_amount_inr)
            ];
            values.forEach(value => {
                const cell = document.createElement("td");
                cell.textContent = value;
                row.appendChild(cell);
            });
            harvestTableBody.appendChild(row);
        });
    };

    const renderLandSummaries = (landSummaries, totals) => {
        landSummaryBody.replaceChildren();
        landSummaryFooter.replaceChildren();

        if (landSummaries.length === 0) {
            appendMessageRow(landSummaryBody, "Add agriculture lands in Section 2 to see per-land results.", 6);
        } else {
            landSummaries.forEach(land => {
                const row = document.createElement("tr");
                const values = [
                    `${land.land_code} - ${land.land_name}`,
                    formatINR(land.expenses_inr),
                    formatINR(land.harvest_gross_inr),
                    formatINR(land.other_earnings_inr),
                    formatINR(land.gross_earnings_inr),
                    formatINR(land.net_earnings_inr)
                ];
                values.forEach(value => {
                    const cell = document.createElement("td");
                    cell.textContent = value;
                    row.appendChild(cell);
                });
                landSummaryBody.appendChild(row);
            });
        }

        const totalRow = document.createElement("tr");
        [
            "All lands",
            formatINR(totals.expenses_inr),
            formatINR(totals.harvest_gross_inr),
            formatINR(totals.other_earnings_inr),
            formatINR(totals.gross_earnings_inr),
            formatINR(totals.net_earnings_inr)
        ].forEach(value => {
            const cell = document.createElement("td");
            cell.textContent = value;
            totalRow.appendChild(cell);
        });
        landSummaryFooter.appendChild(totalRow);
    };

    const renderSettlement = (settlement) => {
        const totals = settlement.totals;
        settlementSeason.textContent =
            `${displaySeasonName(settlement.season)} ${settlement.year}`;
        document.getElementById("agricultureTotalExpenses").textContent =
            formatINR(totals.expenses_inr);
        document.getElementById("agricultureHarvestGross").textContent =
            formatINR(totals.harvest_gross_inr);
        document.getElementById("agricultureOtherEarnings").textContent =
            formatINR(totals.other_earnings_inr);
        document.getElementById("agricultureGrossEarnings").textContent =
            formatINR(totals.gross_earnings_inr);
        document.getElementById("agricultureNetEarnings").textContent =
            formatINR(totals.net_earnings_inr);
        renderHarvestSales(settlement.harvest_sales);
        renderLandSummaries(settlement.land_summaries, totals);
    };

    const renderAnnualSummary = (summary) => {
        const totals = summary.totals;
        const title = `${summary.year} Agriculture Summary`;
        document.getElementById("agricultureYearlyPreviewTitle").textContent = title;
        document.getElementById("agricultureYearSummaryDialogTitle").textContent = title;
        document.getElementById("agricultureYearPreviewExpenses").textContent =
            formatINR(totals.expenses_inr);
        document.getElementById("agricultureYearPreviewGross").textContent =
            formatINR(totals.gross_earnings_inr);
        document.getElementById("agricultureYearPreviewNet").textContent =
            formatINR(totals.net_earnings_inr);
        document.getElementById("agricultureYearTotalExpenses").textContent =
            formatINR(totals.expenses_inr);
        document.getElementById("agricultureYearHarvestGross").textContent =
            formatINR(totals.harvest_gross_inr);
        document.getElementById("agricultureYearOtherEarnings").textContent =
            formatINR(totals.other_earnings_inr);
        document.getElementById("agricultureYearGrossEarnings").textContent =
            formatINR(totals.gross_earnings_inr);
        document.getElementById("agricultureYearNetEarnings").textContent =
            formatINR(totals.net_earnings_inr);

        const addCells = (row, values) => {
            values.forEach(value => {
                const cell = document.createElement("td");
                cell.textContent = value;
                row.appendChild(cell);
            });
        };
        const totalValues = values => [
            formatINR(values.expenses_inr),
            formatINR(values.harvest_gross_inr),
            formatINR(values.other_earnings_inr),
            formatINR(values.gross_earnings_inr),
            formatINR(values.net_earnings_inr)
        ];

        annualSeasonTableBody.replaceChildren();
        summary.seasons.forEach(season => {
            const row = document.createElement("tr");
            addCells(row, [season.label, ...totalValues(season.totals)]);
            annualSeasonTableBody.appendChild(row);
        });
        annualSeasonTableFooter.replaceChildren();
        const annualTotalRow = document.createElement("tr");
        addCells(annualTotalRow, [`${summary.year} total`, ...totalValues(totals)]);
        annualSeasonTableFooter.appendChild(annualTotalRow);

        annualLandTableBody.replaceChildren();
        if (summary.land_summaries.length === 0) {
            appendMessageRow(
                annualLandTableBody,
                "Add agriculture lands in Section 2 to see annual results by land.",
                6
            );
        } else {
            summary.land_summaries.forEach(land => {
                const row = document.createElement("tr");
                addCells(row, [
                    `${land.land_code} - ${land.land_name}`,
                    ...totalValues(land)
                ]);
                annualLandTableBody.appendChild(row);
            });
        }
        annualLandTableFooter.replaceChildren();
        const annualLandTotalRow = document.createElement("tr");
        addCells(annualLandTotalRow, ["All lands", ...totalValues(totals)]);
        annualLandTableFooter.appendChild(annualLandTotalRow);

        annualChart.replaceChildren();
        const maximum = Math.max(
            1,
            ...summary.seasons.flatMap(season => [
                Math.abs(season.totals.expenses_inr),
                Math.abs(season.totals.gross_earnings_inr),
                Math.abs(season.totals.net_earnings_inr)
            ])
        );
        const measures = [
            { key: "expenses_inr", label: "Expenses", className: "expenses" },
            { key: "gross_earnings_inr", label: "Gross", className: "gross" },
            { key: "net_earnings_inr", label: "Net", className: "net" }
        ];
        summary.seasons.forEach(season => {
            const seasonRow = document.createElement("div");
            seasonRow.className = "agriculture-year-chart-row";
            const seasonName = document.createElement("strong");
            seasonName.className = "agriculture-year-chart-season";
            seasonName.textContent = season.label;
            seasonRow.appendChild(seasonName);

            const measuresContainer = document.createElement("div");
            measuresContainer.className = "agriculture-year-chart-measures";
            measures.forEach(measure => {
                const measureRow = document.createElement("div");
                measureRow.className = "agriculture-year-chart-measure";
                const label = document.createElement("span");
                label.className = "agriculture-year-chart-label";
                label.textContent = measure.label;

                const track = document.createElement("span");
                track.className = "agriculture-year-chart-track";
                track.setAttribute("aria-hidden", "true");
                const value = Number(season.totals[measure.key] || 0);
                const bar = document.createElement("span");
                bar.className = `agriculture-year-chart-bar ${measure.className}`;
                if (value < 0) {
                    bar.classList.add("is-negative");
                }
                bar.style.width = `${Math.min(Math.abs(value) / maximum * 50, 50)}%`;
                track.appendChild(bar);

                const amount = document.createElement("span");
                amount.className = "agriculture-year-chart-value";
                amount.textContent = formatINR(value);
                measureRow.append(label, track, amount);
                measuresContainer.appendChild(measureRow);
            });
            seasonRow.appendChild(measuresContainer);
            annualChart.appendChild(seasonRow);
        });
    };

    const loadAnnualSummary = async () => {
        const requestSequence = ++annualSummaryRequestSequence;
        const year = yearSelect.value;
        document.getElementById("agricultureYearlyPreviewTitle").textContent =
            `${year} Agriculture Summary`;
        document.getElementById("agricultureYearSummaryDialogTitle").textContent =
            `${year} Agriculture Summary`;
        [
            "agricultureYearPreviewExpenses",
            "agricultureYearPreviewGross",
            "agricultureYearPreviewNet",
            "agricultureYearTotalExpenses",
            "agricultureYearHarvestGross",
            "agricultureYearOtherEarnings",
            "agricultureYearGrossEarnings",
            "agricultureYearNetEarnings"
        ].forEach(id => {
            document.getElementById(id).textContent = "Loading...";
        });
        appendMessageRow(annualSeasonTableBody, "Loading season totals...");
        annualSeasonTableFooter.replaceChildren();
        appendMessageRow(annualLandTableBody, "Loading land totals...");
        annualLandTableFooter.replaceChildren();
        annualChart.replaceChildren();

        try {
            const query = new URLSearchParams({ year });
            const result = await request(`/api/agriculture/year-summary?${query}`);
            if (requestSequence !== annualSummaryRequestSequence) return;
            setFeedback(annualSummaryFeedback, "");
            renderAnnualSummary(result.data);
        } catch (error) {
            if (requestSequence !== annualSummaryRequestSequence) return;
            setFeedback(annualSummaryFeedback, error.message, true);
            [
                "agricultureYearPreviewExpenses",
                "agricultureYearPreviewGross",
                "agricultureYearPreviewNet",
                "agricultureYearTotalExpenses",
                "agricultureYearHarvestGross",
                "agricultureYearOtherEarnings",
                "agricultureYearGrossEarnings",
                "agricultureYearNetEarnings"
            ].forEach(id => {
                document.getElementById(id).textContent = "—";
            });
            appendMessageRow(annualSeasonTableBody, "Unable to load season totals.");
            appendMessageRow(annualLandTableBody, "Unable to load land totals.");
            annualSeasonTableFooter.replaceChildren();
            annualLandTableFooter.replaceChildren();
            const errorMessage = document.createElement("p");
            errorMessage.className = "agriculture-year-chart-error";
            errorMessage.textContent = "Unable to load the season comparison.";
            annualChart.replaceChildren(errorMessage);
        }
    };

    const loadSettlement = async () => {
        const requestSequence = ++settlementRequestSequence;
        const seasonName = seasonNames[seasonSelect.value];
        const year = yearSelect.value;
        settlementSeason.textContent = `${displaySeasonName(seasonName)} ${year}`;
        [
            "agricultureTotalExpenses",
            "agricultureHarvestGross",
            "agricultureOtherEarnings",
            "agricultureGrossEarnings",
            "agricultureNetEarnings"
        ].forEach(id => {
            document.getElementById(id).textContent = "Loading...";
        });
        appendMessageRow(harvestTableBody, "Loading harvest entries...", 8);
        appendMessageRow(landSummaryBody, "Loading land totals...", 6);
        landSummaryFooter.replaceChildren();
        const query = new URLSearchParams({ year, season: seasonName });
        try {
            const result = await request(`/api/agriculture/settlement?${query}`);
            if (requestSequence !== settlementRequestSequence) return;
            if (harvestFeedback.classList.contains("error")) {
                setFeedback(harvestFeedback, "");
            }
            renderSettlement(result.data);
        } catch (error) {
            if (requestSequence !== settlementRequestSequence) return;
            setFeedback(harvestFeedback, error.message, true);
            [
                "agricultureTotalExpenses",
                "agricultureHarvestGross",
                "agricultureOtherEarnings",
                "agricultureGrossEarnings",
                "agricultureNetEarnings"
            ].forEach(id => {
                document.getElementById(id).textContent = "—";
            });
            appendMessageRow(harvestTableBody, "Unable to load harvest entries.", 8);
            appendMessageRow(landSummaryBody, "Unable to load land totals.", 6);
        }
    };

    const updateHarvestGrossPreview = () => {
        const quantity = Number(harvestQuantity.value);
        const rate = Number(harvestRate.value);
        harvestGrossPreview.textContent =
            quantity > 0 && rate > 0 ? formatINR(quantity * rate) : "₹0.00";
    };

    const updateHarvestUnitFields = () => {
        const isBag = harvestUnitType.value === "Bag";
        harvestUnitSizeField.hidden = !isBag;
        harvestUnitSize.disabled = !isBag;
        harvestUnitSize.required = isBag;
        if (isBag && !harvestUnitSize.value) {
            harvestUnitSize.value = "75";
        } else if (!isBag) {
            harvestUnitSize.value = "";
        }
    };

    const loadActivities = async () => {
        const requestSequence = ++activityRequestSequence;
        const seasonName = seasonNames[seasonSelect.value];
        const year = yearSelect.value;
        recordsTitle.textContent =
            `${displaySeasonName(seasonName)} ${year} · Records across all lands`;
        appendMessageRow(activitiesTableBody, "Loading activity records...");

        const query = new URLSearchParams({ year, season: seasonName });
        try {
            const result = await request(`/api/agriculture/activities?${query}`);
            if (requestSequence === activityRequestSequence) {
                if (activityFeedback.classList.contains("error")) {
                    setFeedback(activityFeedback, "");
                }
                renderActivities(result.data);
            }
        } catch (error) {
            if (requestSequence !== activityRequestSequence) return;
            setFeedback(activityFeedback, error.message, true);
            appendMessageRow(activitiesTableBody, "Unable to load activity records.");
        }
    };

    const loadLands = async () => {
        try {
            const result = await request("/api/agriculture/lands");
            renderLands(result.data);
        } catch (error) {
            setFeedback(landFeedback, error.message, true);
            activityLandSelect.disabled = true;
            activitySaveButton.disabled = true;
            harvestLandSelect.disabled = true;
            harvestSaveButton.disabled = true;
            appendMessageRow(landsTableBody, "Unable to load agriculture lands.");
        }
    };

    const resetLandForm = () => {
        landForm.reset();
        editIdInput.value = "";
        saveButton.textContent = "Add Land";
        cancelButton.hidden = true;
    };

    const setTodayDate = (input) => {
        const now = new Date();
        input.value = new Date(
            now.getTime() - now.getTimezoneOffset() * 60000
        ).toISOString().slice(0, 10);
    };

    const resetActivityForm = () => {
        activityForm.reset();
        setTodayDate(activityDate);
    };

    const resetHarvestForm = () => {
        harvestForm.reset();
        setTodayDate(harvestDate);
        updateHarvestUnitFields();
        updateHarvestGrossPreview();
    };

    const beginEdit = (land) => {
        editIdInput.value = land.id;
        document.getElementById("agricultureLandName").value = land.name;
        const acquisitionType = document.getElementById(
            "agricultureLandAcquisitionType"
        );
        acquisitionType.value = ["Inherited", "Purchased by me"].includes(
            land.acquisition_type
        ) ? land.acquisition_type : "";
        document.getElementById("agricultureLandArea").value = land.area_acres;
        document.getElementById("agricultureLandLocation").value = land.location;
        saveButton.textContent = "Update Land";
        cancelButton.hidden = false;
        setFeedback(landFeedback, `Editing ${land.land_id}.`);
        document.getElementById("agricultureLandName").focus();
    };

    const loadSelectedSeason = () => {
        loadActivities();
        loadSettlement();
    };

    yearSelect.addEventListener("change", () => {
        loadSelectedSeason();
        loadAnnualSummary();
    });
    seasonSelect.addEventListener("change", loadSelectedSeason);

    const minSummaryBtn = document.getElementById("agricultureYearSummaryMin");
    const maxSummaryBtn = document.getElementById("agricultureYearSummaryMax");

    document.getElementById("agricultureYearSummaryOpen").addEventListener("click", () => {
        annualSummaryDialog.classList.remove("is-minimized", "is-maximized");
        maxSummaryBtn.innerHTML = "&#9723;";
        if (!annualSummaryDialog.open) annualSummaryDialog.showModal();
    });

    minSummaryBtn.addEventListener("click", () => {
        const isMinimized = annualSummaryDialog.classList.toggle("is-minimized");
        annualSummaryDialog.classList.remove("is-maximized");
        maxSummaryBtn.innerHTML = "&#9723;";

        // Switch to show() when minimized so the background page remains clickable
        annualSummaryDialog.close();
        if (isMinimized) {
            annualSummaryDialog.show();
        } else {
            annualSummaryDialog.showModal();
        }
    });

    maxSummaryBtn.addEventListener("click", () => {
        const wasMinimized = annualSummaryDialog.classList.contains("is-minimized");
        annualSummaryDialog.classList.remove("is-minimized");

        if (wasMinimized) {
            annualSummaryDialog.close();
            annualSummaryDialog.showModal();
        }

        const isMaximized = annualSummaryDialog.classList.toggle("is-maximized");
        maxSummaryBtn.innerHTML = isMaximized ? "&#10697;" : "&#9723;";
    });

    document.getElementById("agricultureYearSummaryClose").addEventListener(
        "click",
        () => annualSummaryDialog.close()
    );

    annualSummaryDialog.addEventListener("keydown", event => {
        if (event.key !== "Escape") return;
        event.preventDefault();
        annualSummaryDialog.close();
    });

    annualSummaryDialog.addEventListener("click", event => {
        if (annualSummaryDialog.classList.contains("is-minimized")) return;
        if (event.target !== annualSummaryDialog) return;
        const bounds = annualSummaryDialog.getBoundingClientRect();
        const clickedBackdrop = event.clientX < bounds.left
            || event.clientX > bounds.right
            || event.clientY < bounds.top
            || event.clientY > bounds.bottom;
        if (clickedBackdrop) annualSummaryDialog.close();
    });


    harvestUnitType.addEventListener("change", updateHarvestUnitFields);
    harvestQuantity.addEventListener("input", updateHarvestGrossPreview);
    harvestRate.addEventListener("input", updateHarvestGrossPreview);
    cancelButton.addEventListener("click", () => {
        resetLandForm();
        setFeedback(landFeedback, "");
    });

    landForm.addEventListener("submit", async event => {
        event.preventDefault();
        const landId = editIdInput.value;
        const payload = {
            name: document.getElementById("agricultureLandName").value,
            acquisition_type: document.getElementById(
                "agricultureLandAcquisitionType"
            ).value,
            area_acres: document.getElementById("agricultureLandArea").value,
            location: document.getElementById("agricultureLandLocation").value
        };

        setFeedback(landFeedback, landId ? "Updating land..." : "Saving land...");
        try {
            const result = await request(
                landId
                    ? `/api/agriculture/lands/${encodeURIComponent(landId)}`
                    : "/api/agriculture/lands",
                {
                    method: landId ? "PUT" : "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload)
                }
            );
            resetLandForm();
            setFeedback(landFeedback, `${result.data.land_id} saved successfully.`);
            await Promise.all([loadLands(), loadSettlement(), loadAnnualSummary()]);
        } catch (error) {
            setFeedback(landFeedback, error.message, true);
        }
    });

    activityForm.addEventListener("submit", async event => {
        event.preventDefault();
        const seasonName = seasonNames[seasonSelect.value];
        const payload = {
            land_id: activityLandSelect.value,
            year: yearSelect.value,
            season: seasonName,
            date: activityDate.value,
            type: document.getElementById("agricultureActivityType").value,
            details: document.getElementById("agricultureActivityDetails").value,
            amount_inr: document.getElementById("agricultureActivityAmount").value
        };

        setFeedback(activityFeedback, "Saving record...");
        try {
            const result = await request("/api/agriculture/activities", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            resetActivityForm();
            setFeedback(
                activityFeedback,
                `${result.data.type} record saved for ${displaySeasonName(seasonName)} ${yearSelect.value}.`
            );
            await Promise.all([
                loadActivities(),
                loadSettlement(),
                loadAnnualSummary()
            ]);
        } catch (error) {
            setFeedback(activityFeedback, error.message, true);
        }
    });

    harvestForm.addEventListener("submit", async event => {
        event.preventDefault();
        const seasonName = seasonNames[seasonSelect.value];
        const payload = {
            land_id: harvestLandSelect.value,
            year: yearSelect.value,
            season: seasonName,
            date: harvestDate.value,
            crop_name: document.getElementById("agricultureHarvestCrop").value,
            unit_type: harvestUnitType.value,
            quantity: harvestQuantity.value,
            unit_size_kg: harvestUnitType.value === "Bag" ? harvestUnitSize.value : "",
            rate_per_unit: harvestRate.value
        };

        setFeedback(harvestFeedback, "Saving harvest sale...");
        try {
            const result = await request("/api/agriculture/harvest-sales", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            resetHarvestForm();
            setFeedback(
                harvestFeedback,
                `Harvest sale saved. Gross: ${formatINR(result.data.gross_amount_inr)}.`
            );
            await Promise.all([loadSettlement(), loadAnnualSummary()]);
        } catch (error) {
            setFeedback(harvestFeedback, error.message, true);
        }
    });

    landsTableBody.addEventListener("click", async event => {
        const button = event.target.closest("button[data-action]");
        if (!button) return;

        const land = landsById.get(button.dataset.landId);
        if (!land) return;
        if (button.dataset.action === "edit") {
            beginEdit(land);
            return;
        }
        if (button.dataset.action !== "delete") return;
        if (!window.confirm(`Delete ${land.land_id} (${land.name})?`)) return;

        setFeedback(landFeedback, `Deleting ${land.land_id}...`);
        try {
            await request(`/api/agriculture/lands/${encodeURIComponent(land.id)}`, {
                method: "DELETE"
            });
            if (editIdInput.value === String(land.id)) resetLandForm();
            setFeedback(landFeedback, `${land.land_id} deleted.`);
            await Promise.all([loadLands(), loadSettlement(), loadAnnualSummary()]);
        } catch (error) {
            setFeedback(landFeedback, error.message, true);
        }
    });

    setTodayDate(activityDate);
    setTodayDate(harvestDate);
    updateHarvestUnitFields();
    updateHarvestGrossPreview();
    loadLands();
    loadSelectedSeason();
    loadAnnualSummary();
});
