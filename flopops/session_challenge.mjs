export async function sessionChallengeAvailable(endpoint, fetchImpl) {
  try {
    const probe = await fetchImpl(endpoint.replace(/\/$/, "") + "/session/info", {
      redirect: "error", signal: AbortSignal.timeout(10_000),
    });
    await probe.body?.cancel();
    return probe.status === 401 && !probe.headers.has("retry-after")
      && /^[a-f0-9]{64}$/i.test(probe.headers.get("x-flop-session-challenge") ?? "");
  } catch {
    return false;
  }
}
