import { availabilityPill } from "./availability.js";
import { cachedImageSrc, card } from "./card.js";
import { loadCatalog } from "./catalog-data.js";
import { releaseDateLabel } from "./detail.js";
import { fields } from "./fields.js";
import { asList, escapeAttr, escapeHtml, formatDateTime, normalizeText, sourceLabel } from "./format.js";
import { apiFetch } from "./http.js";
import { items, setSelectedExistingIdForSearch } from "./state.js";
import { isExternalResult, manualResults, renderCatalogMergeResults, renderManualResults, reportExternalResultProblem } from "../surfaces/catalog-search.js";
import { curationEmptyState, curationHistoryMode, curationThumb, duplicateSignalsCollide, setCurationFeedback } from "../surfaces/inbox-curation.js";

      export let mergeReview = null;

      export let mergeContext = null;

      export let mergeChoices = {};

      export let mergeSubmitting = false;

      export let mergeRequestSequence = 0;

      // [X12 C5-bis] In "parts" mode: the part number chosen for each member
      // (its ref, or "left"/"right" for a pair), 1..N.
      export let mergePartChoices = {};

      // `mode`: "" (a plain merge), "copies" -- the same merge, worded as copies
      // of one work that keeps every file -- or "parts" -- the same reviewed
      // merge, which also numbers each entry's file as part 1, 2... of one copy.
      export async function openInternalMergeComparator(entry, { mode = "" } = {}) {
        if (Array.isArray(entry?.members) && entry.members.length >= 2) {
          await openMergeComparator({
            type: "internal-group",
            mode,
            members: entry.members.map((member) => ({
              ref: member.ref,
              id: member.id,
              source_file: member.source_file
            }))
          });
          return;
        }
        if (!entry?.primary || !entry?.secondary) return;
        await openMergeComparator({
          type: "internal",
          mode,
          left: {
            id: entry.primary.id,
            source_file: entry.primary.source_file
          },
          right: {
            id: entry.secondary.id,
            source_file: entry.secondary.source_file
          }
        });
      }

      export async function openExternalMergeComparator(index, targetId) {
        const result = manualResults[index];
        const target = items.find((entry) => entry.id === targetId);
        if (!result || !target) {
          setCurationFeedback("La entrada o el resultado ya no están disponibles.", "error");
          return;
        }
        await openMergeComparator({
          type: "external",
          resultIndex: index,
          left: {
            id: target.id,
            source_file: target._source_file || ""
          },
          result
        });
      }

      export async function openMergeComparator(context) {
        mergeContext = context;
        mergeReview = null;
        mergeChoices = {};
        mergePartChoices = {};
        mergeSubmitting = false;
        fields.mergeShowAllFields.checked = false;
        fields.mergeComparatorFeedback.textContent = "";
        fields.mergeComparatorFeedback.dataset.tone = "";
        fields.mergeComparatorTitle.textContent = "Preparando comparación";
        fields.mergeComparatorSubtitle.textContent = "Cargando los valores actuales del catálogo.";
        fields.mergeSurvivorControl.hidden = true;
        fields.mergeComparatorSummary.innerHTML = "";
        fields.mergeComparatorFields.innerHTML = mergeComparatorLoading();
        fields.confirmReviewedMerge.disabled = true;
        fields.mergeDecisionStatus.textContent = "Leyendo entradas";
        fields.mergeDecisionMeta.textContent = "";
        if (!fields.mergeComparatorDialog.open) fields.mergeComparatorDialog.showModal();
        await requestMergeComparison(
          mergeContext.type === "internal-group" ? mergeContext.members[0]?.ref : "left"
        );
      }

      export async function requestMergeComparison(survivorChoice) {
        if (!mergeContext) return;
        const requestId = ++mergeRequestSequence;
        const requestContext = mergeContext;
        if (mergeContext.type === "internal-group") mergeContext.survivor_ref = survivorChoice;
        else mergeContext.survivor_side = survivorChoice;
        fields.mergeComparatorDialog.dataset.loading = "true";
        fields.confirmReviewedMerge.disabled = true;
        fields.mergeComparatorFeedback.textContent = "";
        try {
          let body;
          if (mergeContext.type === "internal-group") {
            const survivor = mergeReview?.members?.find((member) => member.ref === survivorChoice)?.reference
              || mergeContext.members.find((member) => member.ref === survivorChoice);
            body = {
              members: mergeContext.members.map(({ ref, id, source_file }) => ({ ref, id, source_file })),
              survivor: survivor ? { id: survivor.id, source_file: survivor.source_file } : null
            };
          } else {
            body = {
              left: mergeContext.left,
              survivor_side: survivorChoice
            };
            if (mergeContext.type === "internal") body.right = mergeContext.right;
            else body.result = mergeContext.result;
          }
          const response = await apiFetch("/api/curation/compare", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body)
          });
          const payload = await response.json();
          if (!response.ok) throw new Error(payload.reason || `HTTP ${response.status}`);
          if (
            !payload
            || (!(payload.group && Array.isArray(payload.members)) && (!payload.left || !payload.right))
            || !Array.isArray(payload.fields)
            || !Array.isArray(payload.groups)
          ) {
            throw new Error("invalid_comparison_payload");
          }
          if (requestId !== mergeRequestSequence || mergeContext !== requestContext) return;
          mergeReview = payload;
          if (payload.incoming) mergeContext.incoming = payload.incoming;
          mergeChoices = Object.fromEntries(
            payload.fields
              .filter((field) => field.default_choice)
              .map((field) => [field.key, field.default_choice])
          );
          // A survivor change re-reads the comparison: the order already chosen stays.
          if (mergeContext.mode === "parts" && !Object.keys(mergePartChoices).length) {
            const order = payload.file_join?.parts ? asList(payload.file_join.order) : [];
            mergePartChoices = Object.fromEntries(order.map((reference, index) => [reference, index + 1]));
          }
          renderMergeComparator();
        } catch (error) {
          if (requestId !== mergeRequestSequence || mergeContext !== requestContext) return;
          console.error("[catalog-viewer] merge comparison failed", error);
          mergeReview = null;
          fields.mergeComparatorTitle.textContent = "No se pudo comparar";
          fields.mergeComparatorSubtitle.textContent = "Las entradas no fueron modificadas.";
          fields.mergeSurvivorControl.hidden = true;
          fields.mergeComparatorSummary.innerHTML = "";
          fields.mergeComparatorFields.innerHTML = `<div class="curation-empty">
            <strong>Comparación no disponible</strong>
            <p>No pudimos leer ambas entradas. Podés reintentar sin cerrar esta mesa.</p>
            <button class="quiet-action merge-error-action" type="button" data-click="retry-merge-comparison">Reintentar comparación</button>
          </div>`;
          fields.mergeComparatorFeedback.textContent = "La comparación se interrumpió. El catálogo permanece intacto.";
          fields.mergeComparatorFeedback.dataset.tone = "error";
          fields.mergeDecisionStatus.textContent = "Comparación interrumpida";
          fields.mergeDecisionMeta.textContent = "";
        } finally {
          if (requestId === mergeRequestSequence) {
            fields.mergeComparatorDialog.dataset.loading = "false";
          }
        }
      }

      export function retryMergeComparison() {
        if (!mergeContext || fields.mergeComparatorDialog.dataset.loading === "true") return;
        fields.mergeComparatorTitle.textContent = "Preparando comparación";
        fields.mergeComparatorSubtitle.textContent = "Volviendo a leer los valores actuales del catálogo.";
        fields.mergeSurvivorControl.hidden = true;
        fields.mergeComparatorSummary.innerHTML = "";
        fields.mergeComparatorFields.innerHTML = mergeComparatorLoading();
        fields.mergeDecisionStatus.textContent = "Leyendo entradas";
        fields.mergeComparatorFeedback.textContent = "";
        fields.mergeComparatorFeedback.dataset.tone = "";
        requestMergeComparison(
          mergeContext.type === "internal-group"
            ? mergeContext.survivor_ref || mergeContext.members[0]?.ref
            : mergeContext.survivor_side || "left"
        );
      }

      export function mergeTitleFragment(item, other) {
        if (item.year && item.year !== other.year) return `${item.title} (${item.year})`;
        return `${item.title} (${sourceLabel(item.source)})`;
      }

      export function renderMergeComparator() {
        if (!mergeReview) return;
        if (mergeReview.group) {
          renderGroupMergeHeader();
        } else {
          renderPairMergeHeader();
        }

        if (mergeContext?.mode === "parts") renderPartsMergeHeader();
        if (mergeContext?.mode === "copies") renderCopiesMergeHeader();

        const visibleFields = mergeReview.fields.filter((field) => (
          fields.mergeShowAllFields.checked || field.different
        ));
        fields.mergeComparatorFields.innerHTML = mergePartsSection() + mergeReview.groups
          .map((group) => {
            const rows = visibleFields.filter((field) => field.group === group.key);
            if (!rows.length) return "";
            return `<section class="merge-field-group" aria-labelledby="merge-group-${escapeAttr(group.key)}">
              <header>
                <h3 id="merge-group-${escapeAttr(group.key)}">${escapeHtml(group.label)}</h3>
                <span>${rows.length} ${rows.length === 1 ? "campo" : "campos"}</span>
              </header>
              ${rows.map(mergeFieldRow).join("")}
            </section>`;
          })
          .join("") || (mergeContext?.mode === "parts"
            ? ""
            : curationEmptyState("Las entradas coinciden", "No hay diferencias para revisar."));
        updateMergeDecisionStatus();
      }

      // [X12 C5-bis] The members of a "parts" merge, as {key, label, file}.
      export function mergePartMembers() {
        const files = asList(mergeReview?.file_join?.files);
        const fileOf = (key) => files.find((file) => file.ref === key);
        if (mergeReview?.group) {
          return (mergeReview.members || []).map((member, index) => ({
            key: member.ref,
            label: `Entrada ${index + 1}`,
            file: fileOf(member.ref)
          }));
        }
        return [
          { key: "left", label: "Entrada A", file: fileOf("left") },
          { key: "right", label: "Entrada B", file: fileOf("right") }
        ];
      }

      export function renderPartsMergeHeader() {
        const count = mergePartMembers().length;
        fields.mergeComparatorSubtitle.textContent = mergeReview.file_join?.parts
          ? "Unir como partes de la misma obra: queda una sola ficha y cada archivo se numera como parte 1, 2… en el orden que elijas."
          : "Estas entradas no se pueden unir como partes: cada una tiene que traer un único archivo propio.";
        fields.confirmReviewedMerge.textContent = `Unir como ${count} partes`;
      }

      // [X12 C4-A] Copies are not a new kind of data: the merge already keeps
      // every file and ORs en_catalogo. What changes is saying so up front.
      export function renderCopiesMergeHeader() {
        const count = Number(mergeReview.file_join?.file_count || 0);
        fields.mergeComparatorSubtitle.textContent = mergeReview.file_join?.copies
          ? `Son copias de la misma obra: queda una sola ficha con los ${count} archivos. Vista o por ver se elige una sola vez para la obra, y «en catálogo» queda en sí si alguna copia lo estaba.`
          : "Estas entradas no se pueden unir como copias: cada una tiene que traer su propio archivo.";
        fields.confirmReviewedMerge.textContent = `Unir conservando ${count} archivos`;
      }

      export function mergePartsSection() {
        if (mergeContext?.mode !== "parts" || !mergeReview?.file_join?.parts) return "";
        const members = mergePartMembers();
        const numbers = members.map((_, index) => index + 1);
        const rows = members.map((member) => {
          const chosen = Number(mergePartChoices[member.key] || 0);
          const detected = member.file?.detected_part ? `el nombre dice parte ${member.file.detected_part}` : "";
          return `<article class="merge-field-row" data-merge-part="${escapeAttr(member.key)}">
            <header>
              <strong>${escapeHtml(member.label)} · ${escapeHtml(member.file?.name || "Archivo")}</strong>
              <span class="merge-field-signals">${detected ? `<span class="pill muted">${escapeHtml(detected)}</span>` : ""}</span>
            </header>
            <div class="merge-field-options ${numbers.length > 3 ? "many" : numbers.length === 3 ? "three" : "two"}">
              ${numbers.map((number) => `
                <label class="merge-choice">
                  <input type="radio" name="merge-part-${escapeAttr(member.key)}"
                    data-merge-part-choice="${escapeAttr(member.key)}" value="${number}"
                    ${chosen === number ? "checked" : ""}>
                  <span class="merge-choice-label">Parte ${number}</span>
                </label>`).join("")}
            </div>
          </article>`;
        }).join("");
        return `<section class="merge-field-group" aria-labelledby="merge-group-parts">
          <header>
            <h3 id="merge-group-parts">Orden de las partes</h3>
            <span>${members.length} archivos</span>
          </header>
          ${rows}
        </section>`;
      }

      // The chosen order, or null while two members share a part number.
      export function mergePartOrder() {
        const members = mergePartMembers();
        const chosen = members.map((member) => Number(mergePartChoices[member.key] || 0));
        const valid = chosen.every((number) => number >= 1 && number <= members.length)
          && new Set(chosen).size === members.length;
        if (!valid) return null;
        return members
          .map((member, index) => ({ key: member.key, number: chosen[index] }))
          .sort((left, right) => left.number - right.number)
          .map((member) => member.key);
      }

      export function renderGroupMergeHeader() {
        const members = mergeReview.members || [];
        const sharedTitle = members.every((member) => member.title === members[0]?.title)
          ? members[0]?.title
          : "Grupo de duplicados";
        fields.mergeComparatorTitle.textContent = `${sharedTitle || "Grupo de duplicados"} · ${members.length} entradas`;
        fields.mergeComparatorSubtitle.textContent = "Elegí la ficha que conservará la identidad y resolvé cada diferencia del grupo.";
        fields.mergeSurvivorControl.hidden = false;
        fields.mergeSurvivorOptions.innerHTML = members.map((member, index) => `
          <label>
            <input type="radio" name="merge-survivor" value="${escapeAttr(member.ref)}"
              ${member.ref === mergeReview.survivor_ref ? "checked" : ""}>
            <span>Conservar ${index + 1} · ${escapeHtml(member.title || "Sin título")}</span>
          </label>
        `).join("");
        fields.mergeComparatorSummary.classList.add("group");
        fields.mergeComparatorSummary.innerHTML = members.map((member, index) => (
          mergeEntrySummary(
            member,
            `Entrada ${index + 1} de ${members.length}`,
            member.ref === mergeReview.survivor_ref
          )
        )).join("");
        fields.confirmReviewedMerge.textContent = `Combinar ${members.length} entradas`;
      }

      export function renderPairMergeHeader() {
        const rawLeftTitle = mergeReview.left?.title || "Entrada A";
        const rawRightTitle = mergeReview.right?.title || "Entrada B";
        const titlesCollide = Boolean(mergeReview.left && mergeReview.right) && rawLeftTitle === rawRightTitle;
        const needsPosition = titlesCollide
          && String(mergeReview.left.year || "") === String(mergeReview.right.year || "")
          && duplicateSignalsCollide(mergeReview.left, mergeReview.right);
        const leftTitle = needsPosition
          ? `${rawLeftTitle} (Duplicado 1 de 2)`
          : (titlesCollide ? mergeTitleFragment(mergeReview.left, mergeReview.right) : rawLeftTitle);
        const rightTitle = needsPosition
          ? `${rawRightTitle} (Duplicado 2 de 2)`
          : (titlesCollide ? mergeTitleFragment(mergeReview.right, mergeReview.left) : rawRightTitle);
        fields.mergeComparatorTitle.textContent = `${leftTitle} / ${rightTitle}`;
        fields.mergeComparatorSubtitle.textContent = mergeReview.can_select_survivor
          ? "Elegí qué identidad permanece y resolvé los campos señalados."
          : "La entrada del catálogo conservará su identidad.";
        fields.mergeSurvivorControl.hidden = !mergeReview.can_select_survivor;
        fields.mergeSurvivorOptions.innerHTML = `
          <label>
            <input type="radio" name="merge-survivor" value="left" ${mergeReview.survivor_side === "left" ? "checked" : ""}>
            <span>Conservar A · ${escapeHtml(leftTitle)}</span>
          </label>
          <label>
            <input type="radio" name="merge-survivor" value="right" ${mergeReview.survivor_side === "right" ? "checked" : ""}>
            <span>Conservar B · ${escapeHtml(rightTitle)}</span>
          </label>`;
        fields.mergeComparatorSummary.classList.remove("group");
        fields.mergeComparatorSummary.innerHTML = `
          ${mergeEntrySummary(mergeReview.left, "Entrada A", mergeReview.survivor_side === "left", needsPosition ? "Duplicado 1 de 2" : "")}
          <span class="merge-summary-divider" aria-hidden="true">↔</span>
          ${mergeEntrySummary(mergeReview.right, "Entrada B", mergeReview.survivor_side === "right", needsPosition ? "Duplicado 2 de 2" : "")}
        `;
        fields.confirmReviewedMerge.textContent = "Combinar entradas";
      }

      export function mergeEntrySummary(item, label, survivor, positionLabel = "") {
        return `<article class="merge-entry-summary ${survivor ? "survivor" : ""}">
          ${curationThumb(item, true)}
          <div>
            <span>${escapeHtml(label)}${positionLabel ? ` · ${escapeHtml(positionLabel)}` : ""}${survivor ? " · permanece" : ""}</span>
            <strong>${escapeHtml(item.title || "Sin título")}</strong>
            <small>${escapeHtml([item.year, item.kind, sourceLabel(item.source)].filter(Boolean).join(" · "))}</small>
            ${item.added_at ? `<small class="merge-entry-added">Agregada ${escapeHtml(formatDateTime(item.added_at))}</small>` : ""}
            <div class="card-badges">
              ${availabilityPill(item)}
              <span class="pill ${item.local_files_count ? "good" : "muted"}">${item.local_files_count || 0} archivos</span>
            </div>
          </div>
        </article>`;
      }

      export function mergeFieldRow(field) {
        const choice = mergeChoices[field.key] || "";
        const states = mergeReview?.group
          ? groupMergeFieldStates(field)
          : [
              { side: "left", label: "Entrada A", value: field.left },
              ...(field.allowed.includes("combine")
                ? [{ side: "combine", label: mergeCombineLabel(field), value: mergeCombinedValue(field) }]
                : []),
              { side: "right", label: "Entrada B", value: field.right }
            ].filter((state) => field.allowed.includes(state.side));
        const sameValue = mergeReview?.group ? field.values?.[0]?.value : field.left;
        const options = field.different
          ? states.map((state) => `
              <label class="merge-choice ${state.side}">
                <input type="radio" name="merge-field-${escapeAttr(field.key)}"
                  data-merge-choice="${escapeAttr(field.key)}" value="${state.side}"
                  ${choice === state.side ? "checked" : ""}>
                <span class="merge-choice-label">${escapeHtml(state.label)}</span>
                ${mergeValue(state.value, field)}
              </label>
            `).join("")
          : `<div class="merge-field-same">${mergeValue(sameValue, field)}<span>Coinciden</span></div>`;
        return `<article class="merge-field-row ${field.required && !choice ? "needs-decision" : ""}"
          data-merge-field="${escapeAttr(field.key)}">
          <header>
            <strong>${escapeHtml(field.label)}</strong>
            <span class="merge-field-signals">
              ${field.protected ? '<span class="pill warning">protegido</span>' : ""}
              ${field.locked ? '<span class="pill muted">bloqueado</span>' : ""}
              ${field.required && !choice ? '<span class="pill warning">elegir</span>' : ""}
            </span>
          </header>
          <div class="merge-field-options ${states.length > 3 ? "many" : states.length === 3 ? "three" : "two"}">${options}</div>
        </article>`;
      }

      export function groupMergeFieldStates(field) {
        const members = mergeReview?.members || [];
        const memberByRef = new Map(members.map((member, index) => [
          member.ref,
          { member, index }
        ]));
        const states = asList(field.values).map((entry) => {
          const match = memberByRef.get(entry.member_ref);
          return {
            side: entry.member_ref,
            label: `Entrada ${(match?.index ?? 0) + 1}`,
            value: entry.value
          };
        });
        if (field.allowed.includes("combine")) {
          states.push({
            side: "combine",
            label: mergeCombineLabel(field),
            value: mergeCombinedValue(field)
          });
        }
        return states.filter((state) => field.allowed.includes(state.side));
      }

      export function mergeValue(value, field) {
        if (field.strategy === "local_files") {
          const files = Array.isArray(value) ? value : [];
          if (!files.length) return '<span class="merge-value empty">Sin archivos</span>';
          return `<span class="merge-value merge-file-list">${files.map((file) => `
            <span><strong>${escapeHtml(file.name || "Archivo")}</strong><small>${escapeHtml(file.path || file.relative_path || "")}</small></span>
          `).join("")}</span>`;
        }
        if (field.strategy === "list") {
          const values = asList(value);
          return values.length
            ? `<span class="merge-value merge-list-value">${values.map((entry) => `<span>${escapeHtml(entry)}</span>`).join("")}</span>`
            : '<span class="merge-value empty">Sin datos</span>';
        }
        if (field.strategy === "release_dates") {
          const dates = Array.isArray(value) ? value : [];
          return dates.length
            ? `<span class="merge-value merge-list-value">${dates.map((entry) => `<span>${escapeHtml(releaseDateLabel(entry))}</span>`).join("")}</span>`
            : '<span class="merge-value empty">Sin fechas</span>';
        }
        if (field.strategy === "boolean_or") {
          return `<span class="merge-value">${value ? "Sí" : "No"}</span>`;
        }
        if (["page_image", "backdrop_image"].includes(field.key) && value) {
          return `<span class="merge-value merge-image-value">
            <img src="${escapeAttr(cachedImageSrc(String(value)))}" alt="" loading="lazy">
            <small>${escapeHtml(urlHost(value))}</small>
          </span>`;
        }
        const text = String(value ?? "").trim();
        return `<span class="merge-value ${text ? "" : "empty"}">${escapeHtml(text || "Sin datos")}</span>`;
      }

      export function mergeCombinedValue(field) {
        const values = mergeReview?.group
          ? asList(field.values).map((entry) => entry.value)
          : [field.left, field.right];
        if (field.strategy === "list") {
          const seen = new Set();
          return values.flatMap((value) => asList(value)).filter((value) => {
            const key = normalizeText(value);
            if (!key || seen.has(key)) return false;
            seen.add(key);
            return true;
          });
        }
        if (field.strategy === "local_files") {
          const seen = new Set();
          return values.flatMap((value) => asList(value)).filter((file) => {
            const key = `${file.library_id || ""}|${file.relative_path || ""}|${file.path || ""}`.toLowerCase();
            if (seen.has(key)) return false;
            seen.add(key);
            return true;
          });
        }
        if (field.strategy === "release_dates") {
          const seen = new Set();
          return values.flatMap((value) => asList(value)).filter((entry) => {
            const key = `${entry?.date || ""}|${entry?.country || ""}|${entry?.release_type || ""}`.toLowerCase();
            if (!entry?.date || seen.has(key)) return false;
            seen.add(key);
            return true;
          });
        }
        if (field.strategy === "boolean_or") return values.some(Boolean);
        return values[0];
      }

      export function mergeCombineLabel(field) {
        if (field.strategy === "boolean_or") return "Preservar sí";
        if (field.strategy === "local_files") return "Conservar todos";
        if (field.strategy === "release_dates") return "Conservar fechas";
        return "Combinar";
      }

      export function changeMergeChoice(event) {
        const partInput = event.target.closest("[data-merge-part-choice]");
        if (partInput && mergeReview) {
          mergePartChoices[partInput.dataset.mergePartChoice] = Number(partInput.value);
          updateMergeDecisionStatus();
          return;
        }
        const input = event.target.closest("[data-merge-choice]");
        if (!input || !mergeReview) return;
        mergeChoices[input.dataset.mergeChoice] = input.value;
        const row = fields.mergeComparatorFields.querySelector(
          `[data-merge-field="${CSS.escape(input.dataset.mergeChoice)}"]`
        );
        if (row) {
          row.classList.remove("needs-decision");
          row.querySelectorAll(".merge-field-signals .warning").forEach((badge) => {
            if (badge.textContent.trim() === "elegir") badge.remove();
          });
        }
        updateMergeDecisionStatus();
      }

      export async function changeMergeSurvivor(event) {
        const input = event.target.closest('input[name="merge-survivor"]');
        const current = mergeReview?.group ? mergeReview.survivor_ref : mergeReview?.survivor_side;
        if (!input || !mergeReview || input.value === current) return;
        fields.mergeComparatorFields.innerHTML = mergeComparatorLoading();
        fields.mergeDecisionStatus.textContent = "Recalculando resultado";
        await requestMergeComparison(input.value);
      }

      export function updateMergeDecisionStatus() {
        if (!mergeReview) return;
        const unresolved = mergeReview.fields.filter((field) => (
          field.different
          && field.required
          && !field.allowed.includes(mergeChoices[field.key])
        ));
        const different = mergeReview.different_count || 0;
        const partsMode = mergeContext?.mode === "parts";
        const modeBlocked = (partsMode && (!mergeReview.file_join?.parts || !mergePartOrder()))
          || (mergeContext?.mode === "copies" && !mergeReview.file_join?.copies);
        fields.mergeDecisionStatus.textContent = unresolved.length
          ? `${unresolved.length} ${unresolved.length === 1 ? "decisión pendiente" : "decisiones pendientes"}`
          : modeBlocked
            ? (!partsMode
                ? "No se pueden unir como copias"
                : mergeReview.file_join?.parts ? "Cada parte tiene que usarse una sola vez" : "No se pueden unir como partes")
            : partsMode ? "Resultado listo para unir como partes"
              : mergeContext?.mode === "copies" ? "Resultado listo para unir las copias" : "Resultado listo para combinar";
        fields.mergeDecisionMeta.textContent = `${different} ${different === 1 ? "diferencia" : "diferencias"} revisadas`;
        fields.confirmReviewedMerge.disabled = mergeSubmitting || unresolved.length > 0 || modeBlocked;
      }

      export async function submitReviewedMerge() {
        if (!mergeReview || !mergeContext || mergeSubmitting) return;
        mergeSubmitting = true;
        updateMergeDecisionStatus();
        fields.mergeComparatorFeedback.textContent = "Guardando combinación…";
        fields.mergeComparatorFeedback.dataset.tone = "working";
        try {
          let body;
          if (mergeContext.type === "internal-group") {
            const survivor = mergeReview.members.find(
              (member) => member.ref === mergeReview.survivor_ref
            )?.reference;
            body = {
              members: mergeContext.members.map(({ ref, id, source_file }) => ({ ref, id, source_file })),
              survivor: survivor ? { id: survivor.id, source_file: survivor.source_file } : null,
              choices: mergeChoices,
              review_id: mergeReview.review_id,
              history_mode: curationHistoryMode
            };
          } else {
            body = {
              left: mergeContext.left,
              survivor_side: mergeReview.survivor_side,
              choices: mergeChoices,
              review_id: mergeReview.review_id,
              history_mode: curationHistoryMode
            };
          }
          const partsMerge = mergeContext.mode === "parts";
          const copiesMerge = mergeContext.mode === "copies";
          if (partsMerge) {
            const order = mergePartOrder();
            if (!order) throw new Error("Elegí una parte distinta para cada archivo.");
            body.parts = order;
          }
          if (mergeContext.type === "internal") {
            body.right = mergeContext.right;
          } else if (mergeContext.type === "external") {
            body.incoming = mergeContext.incoming || mergeContext.result;
            body.incoming_reviewed = true;
          }
          const response = await apiFetch("/api/curation/merge", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body)
          });
          const payload = await response.json();
          if (!response.ok || !payload.ok) {
            if (response.status === 409) throw new Error("Las entradas cambiaron. Cerrá y volvé a comparar.");
            throw new Error(payload.reason || `HTTP ${response.status}`);
          }
          const externalMerge = mergeContext.type === "external";
          closeMergeComparator(true);
          // [X12 C2] The selection is not cleared: the merged case leaves the
          // queue on reload and the next one takes its place. Clearing it sent
          // the queue back to its first case.
          await loadCatalog();
          // [X12 D] Whatever picked these works for merging can let go of them.
          document.dispatchEvent(new CustomEvent("movie-inbox:merged"));
          setCurationFeedback(
            partsMerge
              ? "Entradas unidas como partes de la misma obra"
              : copiesMerge ? "Copias unidas: la ficha conserva todos los archivos" : "Entradas combinadas",
            "success",
            payload.operation
          );
          if (externalMerge) {
            setSelectedExistingIdForSearch(null);
            fields.manualSearchStatus.textContent = "Combinación guardada. Deshacer está disponible en Bandeja > Actividad.";
            renderManualResults();
            renderCatalogMergeResults();
          }
        } catch (error) {
          console.error("[catalog-viewer] reviewed merge failed", error);
          fields.mergeComparatorFeedback.textContent = error.message || "No se pudo combinar.";
          fields.mergeComparatorFeedback.dataset.tone = "error";
        } finally {
          mergeSubmitting = false;
          updateMergeDecisionStatus();
        }
      }

      export function closeMergeComparator(force = false) {
        if (mergeSubmitting && !force) return;
        mergeRequestSequence += 1;
        if (fields.mergeComparatorDialog.open) fields.mergeComparatorDialog.close();
        mergeReview = null;
        mergeContext = null;
        mergeChoices = {};
        mergePartChoices = {};
        fields.mergeComparatorFeedback.textContent = "";
      }

      export function mergeComparatorLoading() {
        return `<div class="merge-loading" aria-label="Cargando comparación">
          <span></span><span></span><span></span>
        </div>`;
      }

      export function urlHost(value) {
        try {
          return new URL(String(value)).hostname.replace(/^www\./, "");
        } catch (_) {
          return String(value || "");
        }
      }

      export function mergeFieldLabel(key) {
        return {
          title: "Título principal",
          original_title: "Título original",
          spanish_title: "Título en español",
          english_title: "Título en inglés",
          alternative_titles: "Títulos alternativos",
          kind: "Tipo de obra",
          year: "Año",
          release_dates: "Fechas de estreno",
          description: "Descripción",
          wikipedia_extract: "Extracto de Wikipedia",
          genres: "Géneros",
          directors: "Dirección",
          writers: "Guion",
          cast: "Reparto",
          page_image: "Portada",
          backdrop_image: "Imagen panorámica",
          source: "Fuente principal",
          url: "URL principal",
          wikipedia_url: "Wikipedia",
          imdb_url: "IMDb",
          filmaffinity_url: "FilmAffinity",
          myanimelist_url: "MyAnimeList",
          wikipedia_title: "Título de Wikipedia",
          wikidata_id: "Wikidata",
          tmdb_id: "TMDB",
          mal_id: "MyAnimeList ID",
          status: "Estado personal",
          watched_at: "Fecha de vista",
          rating: "Puntaje",
          review: "Review",
          notes: "Notas",
          tags: "Etiquetas",
          en_catalogo: "Disponibilidad manual",
          local_files: "Archivos locales"
        }[key] || key;
      }

      export async function mergeSearchResult(index, targetId) {
        if (!isExternalResult(manualResults[index])) {
          reportExternalResultProblem("Ese resultado no se puede comparar porque no tiene un enlace externo reconocido.");
          return;
        }
        await openExternalMergeComparator(index, targetId);
      }
