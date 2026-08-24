#!/usr/bin/env node
// Simulate SAM2: polygon + positive point + run + save.
import { chromium } from "/home/kong/.bun/install/global/node_modules/playwright/index.mjs";

const url = process.argv[2] || "http://127.0.0.1:8766/web/";
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const errors = [];
page.on("pageerror", e => errors.push(e.message));
page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });

await page.goto(url, { waitUntil: "domcontentloaded" });
await page.waitForTimeout(1200);
await page.evaluate(() => window.map.setView([32.734573, 110.827765], 21));
await page.waitForTimeout(800);

await page.locator("text=标注 Project").click();
await page.locator("#newProject").click();
await page.locator("#drawPolygon").click();

const map = page.locator("#map");
const box = await map.boundingBox();
const cx = box.x + box.width / 2, cy = box.y + box.height / 2;
await page.mouse.click(cx - 80, cy - 50);
await page.mouse.click(cx + 80, cy - 50);
await page.mouse.click(cx + 80, cy + 50);
await page.mouse.click(cx - 80, cy + 50);
await page.locator("#finishPolygon").click();
await page.locator("#positivePoint").click();
await page.mouse.click(cx, cy);
await page.locator("#runSam").click();
await page.waitForFunction(
  () => document.querySelector("#annotationStatus").textContent.includes("SAM2=")
    || document.querySelector("#annotationStatus").textContent.includes("失败"),
  null, { timeout: 300000 }
);
const ran = await page.locator("#annotationStatus").innerText();
console.log("run:", ran);
const fails = [];
if (!ran.includes("SAM2=")) fails.push("SAM2 未成功: " + ran);
else {
  await page.locator("#saveAnnotation").click();
  await page.waitForFunction(
    () => document.querySelector("#annotationStatus").textContent.includes("已保存")
      || document.querySelector("#annotationStatus").textContent.includes("失败"),
    null, { timeout: 30000 }
  );
  const saved = await page.locator("#annotationStatus").innerText();
  console.log("save:", saved);
  if (!saved.includes("已保存")) fails.push("保存失败: " + saved);
}

await page.screenshot({ path: "tests/ui_sam2.png" });
await browser.close();
if (errors.length) fails.push(...errors);
if (fails.length) {
  console.error("FAIL\n" + fails.join("\n"));
  process.exit(1);
}
console.log("sam2 ui ok");
