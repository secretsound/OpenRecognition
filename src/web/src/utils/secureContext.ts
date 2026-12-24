/** Human-readable reason when getUserMedia / mic is blocked. */
export function microphoneBlockedMessage(err?: unknown): string {
  if (typeof window !== "undefined" && !window.isSecureContext) {
    return (
      "Microphone requires a secure connection (HTTPS). " +
      "Open this console over HTTPS, or use localhost. Plain HTTP on a remote hostname will not work."
    );
  }
  if (err instanceof DOMException) {
    if (err.name === "NotAllowedError") {
      return "Microphone permission was denied. Allow access in your browser settings and try again.";
    }
    if (err.name === "NotFoundError") {
      return "No microphone was found on this device.";
    }
    if (err.name === "NotReadableError") {
      return "Microphone is in use by another app or could not be opened.";
    }
  }
  if (err instanceof Error && err.message) return err.message;
  return "Could not access the microphone.";
}

export function isSecureEnoughForMic(): boolean {
  return typeof window !== "undefined" && window.isSecureContext;
}
