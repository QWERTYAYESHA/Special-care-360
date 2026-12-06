import { chromium } from "@playwright/test";
import { readFile, writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import path from "node:path";

const src = path.resolve("..", "docs", "Testing_Report.html");
const wrapped = path.resolve("..", "docs", "Testing_Report.print.html");
const out = path.resolve("..", "docs", "Testing_Report.pdf");

const body = await readFile(src, "utf8");
const css = `
body { font-family: Arial, sans-serif; font-size: 11px; line-height: 1.4; margin: 0; }
h1 { font-size: 22px; } h2 { font-size: 16px; margin-top: 18px; } h3 { font-size: 13px; }
table { border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 9px; table-layout: auto; }
th, td { border: 1px solid #999; padding: 3px 5px; vertical-align: top; word-break: normal; overflow-wrap: break-word; }
th { background: #eee; }
tr { page-break-inside: avoid; }
code, pre { font-size: 9px; white-space: pre-wrap; word-break: break-all; }
`;
await writeFile(wrapped, `<!doctype html><html><head><meta charset="utf-8"><style>${css}</style></head><body>${body}</body></html>`, "utf8");

const browser = await chromium.launch();
const page = await browser.newPage();
await page.goto(pathToFileURL(wrapped).href);
await page.pdf({
  path: out,
  format: "A4",
  landscape: true,
  printBackground: true,
  margin: { top: "12mm", bottom: "12mm", left: "10mm", right: "10mm" },
  displayHeaderFooter: true,
  headerTemplate: "<span></span>",
  footerTemplate: '<div style="font-size:8px;width:100%;text-align:center;"><span class="pageNumber"></span> / <span class="totalPages"></span></div>',
});
await browser.close();
console.log("PDF written:", out);
