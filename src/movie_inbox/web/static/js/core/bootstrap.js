import { setupPeopleCases } from "../surfaces/people-cases.js";
import { handleApiKeySubmit, handleApiKeyClick } from "../surfaces/admin-api-keys.js";
import { initializeCharadesReview } from "../surfaces/charades-review.js";
import { initializeLibrarySound, librarySound } from "./library-sound.js";
import { initializeDevices } from "../surfaces/account-devices.js";
import { handlePosterError, handlePosterLoad } from "./card.js";
import { handleBackCoverImageError, handleBackCoverImageLoad } from "./back-cover-images.js";
import { toggleBackCoverSynopsis } from "./back-cover.js";
import { load, logout } from "./catalog-data.js";
import { cancelPersonalEdit, closeDetail, deleteCatalogItem, discardDetailChanges, editPersonalRecord, editVhsDossier, findLinkForCatalog, handleBackCoverKeydown, handleBeforeUnload, handleDetailFormMutation, hasUnsavedDetailChanges, keepEditingDetail, navigateDetail, openAnotherRandomDetail, openDetail, openDetailFromTrigger, openDetailWithCaseTransition, openRandomDetail, requestDetailTransition, returnToVhsBack, saveDetailChanges, saveEditorChanges, saveMetadata, savePersonal, selectDetailSection } from "./detail.js";
import { fields } from "./fields.js";
import { changeMergeChoice, changeMergeSurvivor, closeMergeComparator, mergeSearchResult, renderMergeComparator, retryMergeComparison, submitReviewedMerge } from "./merge.js";
import { changeInboxMode, goHome, goToAdmin, goToClub, goToCollectionAdd, goToCollectionRoot, goToCollectionSearch, goToImports, goToInbox, restoreRoute, returnToCollection, setInboxMode } from "./router.js";
import { CATALOG_PAGE_SIZE, currentView, inboxMode } from "./state.js";
import { addLibraryExclusionRuleRow, browseManagedLibraryPath, checkManagedLibraryPath, closeLibraryDialog, handleLibraryAction, handleLibraryExclusionRuleRowClick, handleLibraryPathDirectory, openLibraryDialog, parentLibraryPath, saveManagedLibrary, toggleLibraryShareAvailabilityFields, useBrowsedLibraryPath } from "../surfaces/admin-libraries.js";
import { archiveMemberAccount, closeArchiveMemberDialog, closeEditMemberDialog, closeMemberDialog, closePrivacyDialog, closeTemporaryPasswordDialog, copyTemporaryPassword, createMember, handleArchivedMemberAction, handleMemberAction, handleVisibilityChange, openMemberDialog, openPrivacyDialog, refreshAdminData, saveMemberProfile, savePrivacyPreferences, syncPrivacyControls } from "../surfaces/admin-members.js";
import { createPublicPresentation, handlePublicPresentationAction, previewPublicPresentation } from "../surfaces/admin-public-presentations.js";
import { addStreamingRegion, handleStreamingAction, loadStreamingConfiguration, saveStreamingPolicy } from "../surfaces/admin-streaming.js";
import { initializeCollectionFilterPanel, addCollectionFilterSelection, applyCollectionYearRange, changeCollectionMode, changeRandomScope, clearFilter, clearFilters, downloadCatalogExport, randomizeView, render, renderDatabaseMenu, resetViewOrder, setCatalogVisibleCount, setRandomOrder, showMoreCatalogItems, syncCollectionRoute, toggleCatalog, toggleCollectionFilter, toggleWatched } from "../surfaces/catalog-grid.js";
import { addSearchResult, cancelExternalSearch, clearManualSearch, closeDescriptionDialog, dismissDuplicateReview, forceAddSearchResult, nextWikiReview, openSearchDescription, prepareManualMerge, previousWikiReview, renderManualResults, restoreDescriptionFocus, retryExternalSource, runSearch, showMoreCatalogResults, showMoreManualResults } from "../surfaces/catalog-search.js";
import { clearMergeSelection, mergeItems, mergeSelected, toggleMergeSelection } from "../surfaces/merge-selection.js";
import { addCollectionItems, addMissingCollectionItems, addSelectedCollectionItems, changeClubMode, changeCollectionSelection, closeCollectionDetail, closeSharedDetail, loadClub, openCollection, openSharedDetail, selectClubCatalog, showMoreClubItems, toggleCollectionDevices, toggleCollectionFollow, toggleCollectionPublished, toggleMissingCollectionSelection } from "../surfaces/club.js";
import { activateHomeSection, activateHomeShelf, addHomeCollectionItem, focusHomeSearch, getHomePlaybackState, goToHomeCollection, handleHomeFurnitureWheel, handleHomeResize, moveHomeCategorySelector, moveHomeFurniture, moveHomeShelf, moveHomeShelfBay, openHomeCollectionDetail, refreshEditorialHome, returnHomeProgramming, scrollHomeFurniture, selectHomeCategory, selectHomeShelfEntry, syncHomeFurnitureControls } from "../surfaces/home.js";
import { isTextEntryTarget } from "../surfaces/home-search.js";
import { drawHomeRandom, includeUnavailableInHomeRandom, syncHomeRandomScope } from "../surfaces/home-random.js";
import { autoResolveDuplicates, changeCurationHistoryMode, clearCurationHistory, curationHistoryMode, handleCurationClick, loadCurationQueue, moveCurationQueueSelection, resolveIdentities, searchCurationQueue } from "../surfaces/inbox-curation.js";
import { analyzeImportSource, applySelectedImport, changeImportFile, changeImportSelection, handleImportClick, refreshImportMapping, toggleVisibleImportItems } from "../surfaces/inbox-imports.js";
import { changeScannerHistoryMode, changeScannerQueueFilter, clearScannerHistory, handleScannerReviewAction, loadScannerQueue, moveScannerQueueSelection, scannerHistoryMode, searchScannerQueue, selectScannerQueueItem } from "../surfaces/inbox-scanner.js";

      // En Inicio «Buscar» enfoca el buscador del mostrador; en el resto de las vistas
      // sigue abriendo la búsqueda de Colección.
      function runSearchCommand() {
        if (currentView === "home" && !fields.homeView.hidden && focusHomeSearch()) return;
        goToCollectionSearch();
      }

      // `/` lleva al buscador de Inicio desde cualquier vista (volviendo a Inicio si hace
      // falta), salvo que el foco ya esté en un campo de texto o haya un diálogo abierto.
      function handleSearchShortcut(event) {
        if (event.key !== "/" || event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
        if (isTextEntryTarget(event.target) || document.querySelector("dialog[open]")) return;
        if (!focusHomeSearch()) return;
        event.preventDefault();
      }

      // On Home the header command reveals the random VHS instead of opening a dossier
      // (owner decision, 2026-09-13); elsewhere it keeps opening a random dossier.
      function runRandomCommand() {
        if (currentView === "home" && !fields.homeView.hidden) drawHomeRandom({ reveal: true });
        else openRandomDetail();
      }

      document.addEventListener("movie-inbox:merged", () => {
        clearMergeSelection();
        renderManualResults();
      });

      export function handleDelegatedClick(event) {
        const target = event.target.closest("[data-click]");
        if (!target) return;
        event.preventDefault();
        event.stopPropagation();
        const id = target.dataset.id || "";
        const index = Number(target.dataset.index);
        const actions = {
          "edit-vhs-dossier": editVhsDossier,
          "toggle-back-cover-synopsis": () => toggleBackCoverSynopsis(target),
          "return-vhs-back": returnToVhsBack,
          "detail-section": () => selectDetailSection(target.dataset.section),
          "save-editor": saveEditorChanges,
          "open-detail": () => openDetailFromTrigger(target, id),
          "open-shared-detail": () => openSharedDetail(id),
          "open-home-collection-detail": () => { librarySound.play("opening", event); openHomeCollectionDetail(target.dataset.key || "", target.dataset.source || ""); },
          "open-collection": () => openCollection(id),
          "toggle-collection-follow": () => toggleCollectionFollow(id),
          "add-collection-item": () => addCollectionItems([id]),
          "add-home-collection-item": () => addHomeCollectionItem(target.dataset.collectionId || "", id, target),
          "open-home-collection": () => goToHomeCollection(target.dataset.collectionId || id),
          "home-section-action": () => activateHomeSection(target.dataset.sectionId || ""),
          "home-shelf-select": () => { if (selectHomeShelfEntry(target.dataset.sectionId || "", target.dataset.entryKey || "", true)) librarySound.play("selection", event); },
          "home-category-select": () => selectHomeCategory(target.dataset.sectionId || "", true),
          "home-shelf-scroll": () => scrollHomeFurniture(target.dataset.direction || "next"),
          "home-shelf-activate": () => activateHomeShelf(target.dataset.sectionId || "", true),
          "home-programming-return": () => returnHomeProgramming(true),
          "open-detail-with-case-transition": () => { if (target.closest("#homeView")) librarySound.play("opening", event); openDetailWithCaseTransition(target, id); },
          "home-empty-import": goToImports,
          "home-empty-club": goToClub,
          "refresh-home": refreshEditorialHome,
          "menu-inbox": () => { target.closest("details")?.removeAttribute("open"); goToInbox(); },
          "menu-club": () => { target.closest("details")?.removeAttribute("open"); goToClub(); },
          "menu-random": () => { target.closest("details")?.removeAttribute("open"); runRandomCommand(); },
          "home-random-draw": () => drawHomeRandom({ focusSpine: true }),
          "home-random-include-all": includeUnavailableInHomeRandom,
          "home-random-collection": goToCollectionRoot,
          "menu-search": () => { target.closest("details")?.removeAttribute("open"); runSearchCommand(); },
          "menu-add": () => { target.closest("details")?.removeAttribute("open"); goToCollectionAdd(); },
          "toggle-watched": () => runDetailAwareAction(target, () => toggleWatched(event, id, target.dataset.status || "to_watch")),
          "focus-personal": editPersonalRecord,
          "edit-personal": editPersonalRecord,
          "cancel-personal": cancelPersonalEdit,
          "find-link": () => runDetailAwareAction(target, () => findLinkForCatalog(event, id)),
          "save-personal": () => savePersonal(event, id),
          "toggle-catalog": () => runDetailAwareAction(target, () => toggleCatalog(event, id)),
          "delete-item": () => requestDetailTransition(() => deleteCatalogItem(event, id)),
          "save-metadata": () => saveMetadata(event, id),
          "detail-previous": () => navigateDetail(-1),
          "detail-next": () => navigateDetail(1),
          "detail-random": openAnotherRandomDetail,
          "retry-merge-comparison": retryMergeComparison,
          "retry-catalog-load": load,
          "show-more-manual": () => showMoreManualResults(target.dataset.source || ""),
          "retry-external-source": () => retryExternalSource(target.dataset.source || ""),
          "show-more-catalog": showMoreCatalogResults,
          "merge-result": () => mergeSearchResult(index, id),
          "toggle-merge-select": () => { toggleMergeSelection(id); renderManualResults(); },
          "clear-merge-selection": () => { clearMergeSelection(); renderManualResults(); },
          "merge-selected": mergeSelected,
          "merge-ids": () => mergeItems(String(target.dataset.ids || "").split(",").filter(Boolean)),
          "add-result": () => addSearchResult(index),
          "prepare-merge": () => prepareManualMerge(index),
          "show-description": () => openSearchDescription(target.dataset.collection || "", target.dataset.key || ""),
          "force-add": () => forceAddSearchResult(index),
          "dismiss-duplicate": dismissDuplicateReview,
          "clear-filter": () => clearFilter(target.dataset.filter || "", target.dataset.value || ""),
          "clear-all-collection-filters": clearFilters,
          "toggle-collection-filter": () => toggleCollectionFilter(target.dataset.filter || "", target.dataset.value || ""),
          "collection-mode": () => changeCollectionMode(target.dataset.mode || "browse"),
          "collection-return": returnToCollection,
          "collection-external-results": () => {
            fields.externalSearchSection.scrollIntoView({ block: "start", behavior: "instant" });
            fields.externalSearchSection.focus({ preventScroll: true });
          },
          "run-search": runSearch
        };
        actions[target.dataset.click]?.();
      }

      export function handleKeyboardModality(event) {
        if (["Tab", "Enter", " "].includes(event.key)) document.body.dataset.inputMethod = "keyboard";
      }

      export function handlePointerModality() {
        document.body.dataset.inputMethod = "pointer";
      }

      export function runDetailAwareAction(target, action) {
        if (target.closest("#detailDrawer") && hasUnsavedDetailChanges()) {
          requestDetailTransition(action);
          return;
        }
        action();
      }

      // --- wiring: reproduced verbatim from the original app.js bootstrap ---
      document.querySelector("#refresh").addEventListener("click", refreshAdminData);
      fields.searchButton.addEventListener("click", () => runSearch());
      fields.homeShelfCategories.addEventListener("keydown", moveHomeCategorySelector);
      fields.homeSections.addEventListener("keydown", moveHomeShelf);
      fields.homeSections.addEventListener("keydown", moveHomeFurniture);
      fields.homeSections.addEventListener("keydown", moveHomeShelfBay);
      fields.homeSections.addEventListener("wheel", handleHomeFurnitureWheel, { passive: false });
      fields.homeSections.addEventListener("scroll", syncHomeFurnitureControls, { passive: true });
      window.addEventListener("resize", handleHomeResize);
      fields.homeButton.addEventListener("click", goHome);
      fields.catalogButton.addEventListener("click", goToCollectionRoot);
      fields.inboxButton.addEventListener("click", () => goToInbox());
      fields.clubButton.addEventListener("click", goToClub);
      fields.headerSearchButton.addEventListener("click", runSearchCommand);
      fields.headerAddButton.addEventListener("click", goToCollectionAdd);
      setupPeopleCases();
      fields.adminButton.addEventListener("click", goToAdmin);
      fields.privacyButton.addEventListener("click", openPrivacyDialog);
      fields.logoutButton.addEventListener("click", logout);
      initializeDevices();
      initializeCharadesReview();
      fields.createMemberButton.addEventListener("click", openMemberDialog);
      fields.createLibraryButton.addEventListener("click", () => openLibraryDialog());
      fields.catalogExportActions.addEventListener("click", downloadCatalogExport);
      fields.libraryForm.addEventListener("submit", saveManagedLibrary);
      fields.libraryList.addEventListener("click", handleLibraryAction);
      fields.browseLibraryPath.addEventListener("click", () => browseManagedLibraryPath(fields.libraryRootPath.value));
      fields.checkLibraryPath.addEventListener("click", checkManagedLibraryPath);
      fields.libraryPathParent.addEventListener("click", () => browseManagedLibraryPath(parentLibraryPath));
      fields.useLibraryPath.addEventListener("click", useBrowsedLibraryPath);
      fields.libraryPathDirectories.addEventListener("click", handleLibraryPathDirectory);
      fields.addLibraryExclusionRule.addEventListener("click", addLibraryExclusionRuleRow);
      fields.libraryExclusionRuleRows.addEventListener("click", handleLibraryExclusionRuleRowClick);
      fields.libraryShareAvailability.addEventListener("change", toggleLibraryShareAvailabilityFields);
      fields.closeLibraryDialog.addEventListener("click", closeLibraryDialog);
      fields.cancelLibraryDialog.addEventListener("click", closeLibraryDialog);
      fields.libraryDialog.addEventListener("cancel", (event) => {
        event.preventDefault();
        closeLibraryDialog();
      });
      fields.memberForm.addEventListener("submit", createMember);
      fields.memberList.addEventListener("click", handleMemberAction);
      fields.publicPresentationForm.addEventListener("submit", createPublicPresentation);
      fields.previewPublicPresentation.addEventListener("click", previewPublicPresentation);
      fields.publicPresentationList.addEventListener("click", handlePublicPresentationAction);
      fields.publicPresentationPreview.addEventListener("click", handlePublicPresentationAction);
      document.querySelector("#apiKeysList").addEventListener("submit", handleApiKeySubmit);
      document.querySelector("#apiKeysList").addEventListener("click", handleApiKeyClick);
      fields.streamingRegionForm.addEventListener("submit", addStreamingRegion);
      fields.saveStreamingPolicy.addEventListener("click", saveStreamingPolicy);
      fields.streamingRegionList.addEventListener("click", handleStreamingAction);
      fields.archivedMemberList.addEventListener("click", handleArchivedMemberAction);
      fields.closeMemberDialog.addEventListener("click", closeMemberDialog);
      fields.cancelMemberDialog.addEventListener("click", closeMemberDialog);
      fields.showMemberPassword.addEventListener("change", () => {
        fields.memberTemporaryPassword.type = fields.showMemberPassword.checked ? "text" : "password";
      });
      fields.copyTemporaryPassword.addEventListener("click", copyTemporaryPassword);
      fields.closeTemporaryPasswordDialog.addEventListener("click", closeTemporaryPasswordDialog);
      fields.finishTemporaryPassword.addEventListener("click", closeTemporaryPasswordDialog);
      fields.memberDialog.addEventListener("cancel", (event) => {
        event.preventDefault();
        closeMemberDialog();
      });
      fields.temporaryPasswordDialog.addEventListener("cancel", (event) => {
        event.preventDefault();
        closeTemporaryPasswordDialog();
      });
      fields.privacyForm.addEventListener("submit", savePrivacyPreferences);
      fields.catalogShared.addEventListener("change", syncPrivacyControls);
      fields.closePrivacyDialog.addEventListener("click", closePrivacyDialog);
      fields.cancelPrivacy.addEventListener("click", closePrivacyDialog);
      fields.privacyDialog.addEventListener("cancel", (event) => {
        event.preventDefault();
        closePrivacyDialog();
      });
      fields.editMemberForm.addEventListener("submit", saveMemberProfile);
      fields.closeEditMemberDialog.addEventListener("click", closeEditMemberDialog);
      fields.cancelEditMember.addEventListener("click", closeEditMemberDialog);
      fields.editMemberDialog.addEventListener("cancel", (event) => {
        event.preventDefault();
        closeEditMemberDialog();
      });
      fields.archiveMemberForm.addEventListener("submit", archiveMemberAccount);
      fields.closeArchiveMemberDialog.addEventListener("click", closeArchiveMemberDialog);
      fields.cancelArchiveMember.addEventListener("click", closeArchiveMemberDialog);
      fields.archiveMemberDialog.addEventListener("cancel", (event) => {
        event.preventDefault();
        closeArchiveMemberDialog();
      });
      fields.refreshClub.addEventListener("click", () => loadClub({ announce: true }));
      fields.clubModeTabs.addEventListener("click", changeClubMode);
      fields.clubMemberTabs.addEventListener("click", selectClubCatalog);
      fields.clubLoadMore.addEventListener("click", showMoreClubItems);
      fields.backToCollections.addEventListener("click", closeCollectionDetail);
      fields.collectionFollowButton.addEventListener("click", toggleCollectionFollow);
      fields.collectionPublishButton.addEventListener("click", toggleCollectionPublished);
      fields.collectionDevicesButton.addEventListener("click", toggleCollectionDevices);
      fields.selectMissingCollectionItems.addEventListener("change", toggleMissingCollectionSelection);
      fields.collectionItems.addEventListener("change", changeCollectionSelection);
      fields.addCollectionSelection.addEventListener("click", addSelectedCollectionItems);
      fields.addMissingCollectionItems.addEventListener("click", addMissingCollectionItems);
      fields.closeSharedDetail.addEventListener("click", closeSharedDetail);
      fields.sharedDetailDialog.addEventListener("cancel", (event) => {
        event.preventDefault();
        closeSharedDetail();
      });
      fields.sharedDetailDialog.addEventListener("click", (event) => {
        if (event.target === fields.sharedDetailDialog) closeSharedDetail();
      });
      fields.refreshCuration.addEventListener("click", () => loadCurationQueue({ announce: true }));
      fields.inboxView.addEventListener("click", handleCurationClick);
      fields.curationQueue.addEventListener("keydown", moveCurationQueueSelection);
      fields.curationQueueSearch.addEventListener("input", searchCurationQueue);
      fields.inboxModeTabs.addEventListener("click", changeInboxMode);
      fields.scannerQueue.addEventListener("click", selectScannerQueueItem);
      fields.scannerQueue.addEventListener("keydown", moveScannerQueueSelection);
      fields.scannerQueueFilters.addEventListener("click", changeScannerQueueFilter);
      fields.scannerQueueSearch.addEventListener("input", searchScannerQueue);
      fields.scannerQueueDetail.addEventListener("click", handleScannerReviewAction);
      fields.scannerQueueDetail.addEventListener("submit", handleScannerReviewAction);
      fields.refreshScannerQueue.addEventListener("click", () => loadScannerQueue({ announce: true }));
      fields.persistScannerHistory.checked = scannerHistoryMode === "persistent";
      fields.persistScannerHistory.nextElementSibling.textContent = scannerHistoryMode === "persistent"
        ? "Historial persistente"
        : "Sólo esta sesión";
      fields.persistScannerHistory.addEventListener("change", changeScannerHistoryMode);
      fields.clearScannerHistory.addEventListener("click", clearScannerHistory);
      fields.importInboxPanel.addEventListener("click", handleImportClick);
      fields.importSourceForm.addEventListener("submit", analyzeImportSource);
      fields.importApplyForm.addEventListener("submit", applySelectedImport);
      fields.importFile.addEventListener("change", changeImportFile);
      fields.importFormat.addEventListener("change", refreshImportMapping);
      fields.importContent.addEventListener("blur", refreshImportMapping);
      fields.importPreviewRows.addEventListener("change", changeImportSelection);
      fields.selectVisibleImportItems.addEventListener("change", toggleVisibleImportItems);
      fields.persistCurationHistory.checked = curationHistoryMode === "persistent";
      fields.persistCurationHistory.nextElementSibling.textContent = curationHistoryMode === "persistent"
        ? "Historial persistente"
        : "Sólo esta sesión";
      fields.persistCurationHistory.addEventListener("change", changeCurationHistoryMode);
      fields.clearCurationHistory.addEventListener("click", clearCurationHistory);
      fields.autoResolveCuration.addEventListener("click", autoResolveDuplicates);
      fields.resolveIdentitiesCuration.addEventListener("click", resolveIdentities);
      fields.randomButton.addEventListener("click", runRandomCommand);
      fields.randomCatalogOnly.addEventListener("change", () => {
        changeRandomScope(fields.randomCatalogOnly);
        if (currentView === "home") syncHomeRandomScope();
      });
      fields.cancelSearch.addEventListener("click", cancelExternalSearch);
      fields.reviewPrevious.addEventListener("click", previousWikiReview);
      fields.reviewNext.addEventListener("click", nextWikiReview);
      fields.backToCollection.addEventListener("click", () => {
        if (history.length > 1) history.back();
        else goToCollectionRoot();
      });
      fields.externalSource.addEventListener("change", renderDatabaseMenu);
      initializeCollectionFilterPanel();
      fields.clearFilters.addEventListener("click", clearFilters);
      [
        [fields.decadeFilter, "decade"],
        [fields.genreFilter, "genre"],
        [fields.directorFilter, "director"],
        [fields.sourceFilter, "source"]
      ].forEach(([field, filter]) => field.addEventListener("change", () => {
        if (!field.value) return;
        addCollectionFilterSelection(filter, field.value);
        field.value = "";
      }));
      fields.applyYearRange.addEventListener("click", applyCollectionYearRange);
      [fields.yearFromFilter, fields.yearToFilter].forEach((field) => field.addEventListener("keydown", (event) => {
        if (event.key === "Enter") applyCollectionYearRange();
      }));
      fields.clearManualSearch.addEventListener("click", () => clearManualSearch());
      fields.startWikiReview.addEventListener("click", () => goToInbox("missing_link"));
      fields.previousWikiReview.addEventListener("click", previousWikiReview);
      fields.nextWikiReview.addEventListener("click", nextWikiReview);
      fields.randomizeView.addEventListener("click", randomizeView);
      fields.resetOrder.addEventListener("click", resetViewOrder);
      fields.showDuplicates.addEventListener("click", () => goToInbox("duplicate"));
      fields.closeDetail.addEventListener("click", closeDetail);
      fields.detailDrawer.addEventListener("keydown", handleBackCoverKeydown);
      fields.detailDrawer.addEventListener("cancel", (event) => {
        event.preventDefault();
        closeDetail();
      });
      // The back cover draws its close control only for keyboard users.
      document.addEventListener("pointerdown", () => { fields.detailDrawer.dataset.input = "pointer"; }, true);
      document.addEventListener("keydown", () => { fields.detailDrawer.dataset.input = "keyboard"; }, true);
      fields.detailDrawer.addEventListener("click", (event) => {
        // The back cover fills the viewport with no frame, so its empty surroundings
        // behave like the backdrop.
        const backCoverSurroundings = fields.detailDrawer.dataset.detailMode === "back-cover"
          && (event.target === fields.detailBody || event.target.classList.contains("movie-dialog-surface"));
        if (event.target === fields.detailDrawer || backCoverSurroundings) closeDetail();
      });
      fields.detailBody.addEventListener("input", handleDetailFormMutation);
      fields.detailBody.addEventListener("change", handleDetailFormMutation);
      fields.keepEditingDetail.addEventListener("click", keepEditingDetail);
      fields.discardDetailChanges.addEventListener("click", discardDetailChanges);
      fields.saveDetailChanges.addEventListener("click", saveDetailChanges);
      fields.unsavedDetailDialog.addEventListener("cancel", (event) => {
        event.preventDefault();
        keepEditingDetail();
      });
      fields.unsavedDetailDialog.addEventListener("click", (event) => {
        if (event.target === fields.unsavedDetailDialog) keepEditingDetail();
      });
      fields.catalogLoadMore.addEventListener("click", showMoreCatalogItems);
      fields.closeDescriptionDialog.addEventListener("click", closeDescriptionDialog);
      fields.descriptionDialog.addEventListener("cancel", (event) => {
        event.preventDefault();
        closeDescriptionDialog();
      });
      fields.descriptionDialog.addEventListener("close", restoreDescriptionFocus);
      fields.closeMergeComparator.addEventListener("click", () => closeMergeComparator());
      fields.cancelMergeComparator.addEventListener("click", () => closeMergeComparator());
      fields.confirmReviewedMerge.addEventListener("click", submitReviewedMerge);
      fields.mergeShowAllFields.addEventListener("change", renderMergeComparator);
      fields.mergeSurvivorControl.addEventListener("change", changeMergeSurvivor);
      fields.mergeComparatorFields.addEventListener("change", changeMergeChoice);
      fields.mergeComparatorDialog.addEventListener("cancel", (event) => {
        event.preventDefault();
        closeMergeComparator();
      });
      fields.mergeComparatorDialog.addEventListener("click", (event) => {
        if (event.target === fields.mergeComparatorDialog) closeMergeComparator();
      });
      fields.query.addEventListener("keydown", (event) => {
        if (event.key === "Enter") runSearch();
        if (event.key === "Escape") clearManualSearch();
      });
      document.addEventListener("visibilitychange", handleVisibilityChange);
      document.addEventListener("keydown", handleKeyboardModality, true);
      document.addEventListener("keydown", handleSearchShortcut);
      document.addEventListener("pointerdown", handlePointerModality, true);
      window.addEventListener("beforeunload", handleBeforeUnload);
      window.addEventListener("popstate", restoreRoute);
      document.addEventListener("load", handlePosterLoad, true);
      document.addEventListener("error", handlePosterError, true);
      document.addEventListener("load", handleBackCoverImageLoad, true);
      document.addEventListener("error", handleBackCoverImageError, true);
      document.addEventListener("click", handleDelegatedClick);
      fields.sort.addEventListener("input", () => {
        setRandomOrder([]);
        setCatalogVisibleCount(CATALOG_PAGE_SIZE);
        render();
        syncCollectionRoute("push");
      });
      setInboxMode(inboxMode, { loadData: false });
      load();

      // tests/browser/test_ui_browser.py drives these directly via page.evaluate()
      // as a shortcut past UI paths that are inconvenient to script (e.g. reaching
      // the description dialog without a live external search result). ES modules
      // don't leak bindings to the page's global scope like the old flat script did,
      // so re-attach only the handful Playwright actually calls this way.
      window.openDetail = openDetail;
      window.closeDetail = closeDetail;
      window.openSearchDescription = openSearchDescription;
      window.getHomePlaybackState = getHomePlaybackState;

initializeLibrarySound();
