const listeners = new Map();
let nextPopoverId = 1;

export function createPopoverMember(onClose) {
  const id = nextPopoverId++;
  listeners.set(id, onClose);
  return {
    notifyOpen() {
      for (const [otherId, closeOther] of listeners.entries()) {
        if (otherId !== id) {
          closeOther();
        }
      }
    },
    dispose() {
      listeners.delete(id);
    }
  };
}
