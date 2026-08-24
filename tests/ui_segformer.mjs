#!/usr/bin/env node
// Simulate SegFormer toolbox: box / obb / polygon.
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

const map = page.locator("#map");
const box = await map.boundingBox();
const cx = box.x + box.width / 2, cy = box.y + box.height / 2;
const fails = [];

async function dragBox() {
  await page.locator('[data-tool="box"]').click();
  const active = await page.locator('[data-tool="box"]').evaluate(el => el.classList.contains("active"));
  if (!active) fails.push("矩形工具未高亮");
  await page.mouse.move(cx - 70, cy - 50);
  await page.mouse.down();
  await page.mouse.move(cx + 70, cy + 50, { steps: 8 });
  await page.mouse.up();
  await page.waitForFunction(
    () => document.querySelector("#segmentStatus").textContent.includes("水体比例")
      || document.querySelector("#segmentStatus").textContent.includes("失败"),
    null, { timeout: 180000 }
  );
  return page.locator("#segmentStatus").innerText();
}

async function clickPoly() {
  await page.locator('[data-tool="poly"]').click();
  await page.mouse.click(cx - 70, cy - 50);
  await page.mouse.click(cx + 70, cy - 50);
  await page.mouse.click(cx + 70, cy + 50);
  await page.locator('[data-tool="finish"]').click();
  await page.waitForFunction(
    () => document.querySelector("#segmentStatus").textContent.includes("水体比例")
      || document.querySelector("#segmentStatus").textContent.includes("失败"),
    null, { timeout: 180000 }
  );
  return page.locator("#segmentStatus").innerText();
}

const boxStatus = await dragBox();
console.log("box:", boxStatus);
if (!boxStatus.includes("水体比例")) fails.push("矩形识别未成功: " + boxStatus);

const polyStatus = await clickPoly();
console.log("poly:", polyStatus);
if (!polyStatus.includes("水体比例")) fails.push("多边形识别未成功: " + polyStatus);

await page.screenshot({ path: "tests/ui_segformer.png" });
await browser.close();
if (errors.length) fails.push(...errors);
if (fails.length) {
  console.error("FAIL\n" + fails.join("\n"));
  process.exit(1);
}
console.log("segformer ui ok");
