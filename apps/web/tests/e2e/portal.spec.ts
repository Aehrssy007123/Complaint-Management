import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

function readSeedCredentials(): { email: string; password: string } {
  const rootEnv = path.resolve(process.cwd(), "../../.env");
  let email = process.env.ADMIN_SEED_EMAIL ?? "admin@shoption.in";
  let password = process.env.ADMIN_SEED_PASSWORD ?? "";

  if (fs.existsSync(rootEnv)) {
    for (const raw of fs.readFileSync(rootEnv, "utf8").split(/\r?\n/)) {
      const line = raw.trim();
      if (!line || line.startsWith("#") || !line.includes("=")) continue;
      const idx = line.indexOf("=");
      const k = line.slice(0, idx).trim();
      const v = line.slice(idx + 1).trim();
      if (k === "ADMIN_SEED_EMAIL" && v) email = v;
      if (k === "ADMIN_SEED_PASSWORD" && v) password = v;
    }
  }
  return { email, password };
}

function buildMinimalWavBuffer(): Buffer {
  const sampleRate = 16000;
  const numSamples = 8000;
  const dataSize = numSamples * 2;
  const buf = Buffer.alloc(44 + dataSize);
  buf.write("RIFF", 0);
  buf.writeUInt32LE(36 + dataSize, 4);
  buf.write("WAVE", 8);
  buf.write("fmt ", 12);
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20);
  buf.writeUInt16LE(1, 22);
  buf.writeUInt32LE(sampleRate, 24);
  buf.writeUInt32LE(sampleRate * 2, 28);
  buf.writeUInt16LE(2, 32);
  buf.writeUInt16LE(16, 34);
  buf.write("data", 36);
  buf.writeUInt32LE(dataSize, 40);
  return buf;
}

test.describe("Complaint Portal E2E", () => {
  test("public audio upload accepts valid WAV and returns reference ID", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Upload recording" })).toBeVisible();

    const fileInput = page.getByLabel("Audio recording file");
    await fileInput.setInputFiles({
      name: "e2e_sample.wav",
      mimeType: "audio/wav",
      buffer: buildMinimalWavBuffer(),
    });

    await page.getByLabel("Customer / Dealer name (optional)").fill("E2E Farmer");
    await page.getByRole("button", { name: "Upload recording" }).click();

    await expect(page.getByText("Recording received")).toBeVisible();
    await expect(page.getByText("uploaded", { exact: true })).toBeVisible();
  });

  test("admin login, filter complaints, and update status on detail page", async ({ page }) => {
    const { email, password } = readSeedCredentials();
    test.skip(!password, "ADMIN_SEED_PASSWORD must be configured in root .env for E2E login.");

    // Unauthenticated visit redirects to /login
    await page.goto("/complaints");
    await expect(page).toHaveURL(/\/login/);

    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password").fill(password);
    await page.getByRole("button", { name: "Sign in" }).click();

    await expect(page).toHaveURL(/\/complaints/);
    await expect(page.getByRole("heading", { name: "Complaints" })).toBeVisible();

    // Filter by product GBRU
    await page.getByLabel("Filter by product").selectOption("GBRU");
    await expect(page.getByRole("table")).toBeVisible();
    await expect(page.getByRole("link", { name: /GBRU/i }).first()).toBeVisible();

    // Toggle to Grouped view and back
    await page.getByRole("button", { name: "Grouped" }).click();
    await expect(page.getByRole("button", { name: /GBRU/i }).first()).toBeVisible();
    await page.getByRole("button", { name: "Table" }).click();

    // Navigate to first complaint detail and update status
    await page.locator("tbody tr a").first().click();
    await expect(page).toHaveURL(/\/complaints\/[0-9a-f-]+/);
    await expect(page.getByRole("heading", { name: "Transcript" })).toBeVisible();

    const statusSelect = page.getByLabel("Update complaint status");
    const currentStatus = await statusSelect.inputValue();
    const targetStatus = currentStatus === "in_progress" ? "pending" : "in_progress";
    await statusSelect.selectOption(targetStatus);
    await expect(statusSelect).toHaveValue(targetStatus);

    // Analytics page renders
    await page.getByRole("link", { name: "Analytics" }).click();
    await expect(page).toHaveURL(/\/analytics/);
    await expect(page.getByRole("heading", { name: "Analytics" })).toBeVisible();
  });
});
