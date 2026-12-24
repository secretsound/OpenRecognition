import { onBeforeUnmount, onMounted, ref } from "vue";
import type { ConsoleEvent } from "@/types/api";

type Listener = (event: ConsoleEvent) => void;

const connected = ref(false);
const dropped = ref(false);
const listeners = new Set<Listener>();
let source: EventSource | null = null;
let retry = 0;
let retryTimer: ReturnType<typeof setTimeout> | null = null;
let started = false;

function clearRetry() {
  if (retryTimer) {
    clearTimeout(retryTimer);
    retryTimer = null;
  }
}

function closeSource() {
  source?.close();
  source = null;
}

function scheduleReconnect() {
  if (retryTimer || !started) return;
  const delay = Math.min(15_000, 1000 * 2 ** retry);
  retry += 1;
  retryTimer = setTimeout(() => {
    retryTimer = null;
    connect();
  }, delay);
}

function connect() {
  if (!started) return;
  closeSource();
  const es = new EventSource("/v1/events/stream");
  source = es;
  es.onopen = () => {
    connected.value = true;
    dropped.value = false;
    retry = 0;
  };
  es.onmessage = (msg) => {
    try {
      const event = JSON.parse(msg.data) as ConsoleEvent;
      for (const listener of listeners) listener(event);
    } catch {
      /* ignore malformed frames */
    }
  };
  es.onerror = () => {
    connected.value = false;
    dropped.value = true;
    closeSource();
    scheduleReconnect();
  };
}

function start() {
  if (started) return;
  started = true;
  connect();
}

function stopIfIdle() {
  if (listeners.size > 0) return;
  started = false;
  connected.value = false;
  dropped.value = false;
  retry = 0;
  clearRetry();
  closeSource();
}

/** Same-origin EventSource; session cookie is sent automatically. Reconnects after a drop. */
export function useEventStream(onEvent?: Listener) {
  onMounted(() => {
    if (onEvent) listeners.add(onEvent);
    start();
  });
  onBeforeUnmount(() => {
    if (onEvent) listeners.delete(onEvent);
    stopIfIdle();
  });
  return { connected, dropped };
}

export function useEventStreamStatus() {
  return useEventStream();
}
