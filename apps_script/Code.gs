// Bound Google Sheets script. Install once in Extensions > Apps Script.
const MAIN = ["Home", "Today's Actions", "Applied jobs"];
function compactTracker() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const home = ss.getSheetByName("Home");
  if (!home) throw new Error("Run the GitHub workflow first.");
  home.showSheet().activate();
  ss.getSheets().forEach(s => {
    if (MAIN.includes(s.getName())) s.showSheet();
    else s.hideSheet();
  });
}
function onOpen() {
  SpreadsheetApp.getUi().createMenu("Job Tracker")
    .addItem("Home / collapse tabs", "compactTracker")
    .addItem("Show Companies configuration", "openCompanies")
    .addItem("Show Company catalog", "openCatalog")
    .addItem("Show Outreach", "openOutreach")
    .addItem("Show Follow ups", "openFollowups")
    .addItem("Show Run log", "openRunLog").addToUi();
}
function openTab(name) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const target = ss.getSheetByName(name);
  if (!target) { ss.toast("Tab not created yet: " + name); return; }
  target.showSheet().activate();
}
function openCompanies(){ openTab("Companies"); }
function openCatalog(){ openTab("Company catalog"); }
function openOutreach(){ openTab("Outreach"); }
function openFollowups(){ openTab("Follow ups"); }
function openRunLog(){ openTab("Run log"); }
function onEdit(e) {
  if (!e || !e.range || e.range.getSheet().getName() !== "Home") return;
  const r = e.range;
  if (r.getNumRows() !== 1 || r.getNumColumns() !== 1 || r.getRow() < 2 || ![7,8].includes(r.getColumn()) || e.value !== "TRUE") return;
  const name = r.getSheet().getRange(r.getRow(),1).getDisplayValue();
  r.setValue(false);
  if (!name) return;
  compactTracker();
  openTab(name + (r.getColumn() === 8 ? " - Recruiters" : ""));
}
