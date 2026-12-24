function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** Wait until the process answers /health after a restart. */
export async function waitForServiceBack(timeoutMs = 90_000) {
  await sleep(1200);
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch("/health", { credentials: "include" });
      if (res.ok) return;
    } catch {
      /* service down */
    }
    await sleep(1500);
  }
  throw new Error("The server did not come back. Refresh the page in a moment.");
}
