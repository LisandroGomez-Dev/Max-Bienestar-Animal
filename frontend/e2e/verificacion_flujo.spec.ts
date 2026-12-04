import { expect, test } from "@playwright/test";

test("Flujo completo en Edge: Acceso, Dashboard, Casos, Recepción y Simulador", async ({
  page,
}) => {
  const erroresConsola: string[] = [];
  page.on("pageerror", (err) => erroresConsola.push(err.message));

  // 1. Acceso con clave demo
  await page.goto("/acceso");
  await page.getByPlaceholder(/clave/i).fill("demo-bienestar-2026");
  await page.getByRole("button", { name: /ingresar/i }).click();
  await page.waitForURL("**/");

  // 2. Verificar menu de 4 secciones
  await expect(page.getByRole("link", { name: "Dashboard" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Casos" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Recepción" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Simulador WhatsApp" })).toBeVisible();

  // 3. Dashboard: filtro Estado SAC, KPIs nuevos y Resumen de Gestion SAC (Opcion B)
  await expect(page.getByText("Estado SAC")).toBeVisible();
  await expect(page.getByText("En revisión").first()).toBeVisible();
  await expect(page.locator("span", { hasText: /^Enviados al SAC$/ }).first()).toBeVisible();
  await expect(page.getByText("Resumen de Gestión SAC")).toBeVisible();
  await expect(page.getByText("Comparador de Períodos")).toHaveCount(0);

  // 4. Casos: verificar 4 estados y ausencia de los retirados
  await page.getByRole("link", { name: "Casos" }).click();
  await page.waitForURL("**/casos");
  const selectEstado = page.locator("select").first();
  await expect(selectEstado).toBeVisible();
  const opcionesTexto = await selectEstado.locator("option").allInnerTexts();
  expect(opcionesTexto).toContain("Pendiente");
  expect(opcionesTexto).toContain("En proceso");
  expect(opcionesTexto).toContain("En revisión");
  expect(opcionesTexto).toContain("Solucionado");
  expect(opcionesTexto).not.toContain("Pendiente de confirmación");
  expect(opcionesTexto).not.toContain("Desestimado");

  // 5. Recepcion: verificar ambas pestanas y registros reales
  await page.getByRole("link", { name: "Recepción", exact: true }).click();
  await page.waitForURL("**/recepcion");
  await expect(page.getByRole("button", { name: /Listos para cargar al SAC/i })).toBeVisible();
  const btnEnviados = page.getByRole("button", { name: /Enviados al SAC/i });
  await expect(btnEnviados).toBeVisible();
  await btnEnviados.click();
  await expect(page.getByText(/Enviado /i).first()).toBeVisible({ timeout: 10_000 });

  // 6. Simulador WhatsApp: verificar carga y consulta de casos de hoy
  await page.getByRole("link", { name: "Simulador WhatsApp" }).click();
  await page.waitForURL("**/simulador");
  const inputMsg = page.locator("textarea, input[type='text']").last();
  await expect(inputMsg).toBeVisible();
  await inputMsg.fill("Max que casos llegaron hoy?");
  await inputMsg.press("Enter");
  await expect(page.getByText(/hoy.*casos|0 casos|ingresaron/i).first()).toBeVisible({ timeout: 20_000 });

  expect(erroresConsola).toEqual([]);
});
