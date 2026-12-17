// Thin fetch wrapper for the dashboard API (local mock server today, API Gateway later).

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      headers: { Accept: "application/json", ...(options.headers || {}) },
      ...options,
    });
  } catch {
    throw new ApiError("Cannot reach the Bug Time Machine API.", 0);
  }
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    const detail = payload && payload.error ? payload.error : `Request failed with status ${response.status}.`;
    throw new ApiError(detail, response.status);
  }
  return payload;
}

export function getInbox({ service, env }) {
  const q = new URLSearchParams({ service, env });
  return request(`/api/inbox?${q}`);
}

export function getSnapshot(id) {
  return request(`/api/snapshots/${encodeURIComponent(id)}`);
}

export function runReplay(id, { user = "tirup" } = {}) {
  const q = new URLSearchParams({ user });
  return request(`/api/snapshots/${encodeURIComponent(id)}/replay?${q}`, { method: "POST" });
}

export function getReplays({ service, env }) {
  const q = new URLSearchParams({ service, env });
  return request(`/api/replays?${q}`);
}

export function getPrivacy({ service, env }) {
  const q = new URLSearchParams({ service, env });
  return request(`/api/privacy?${q}`);
}
