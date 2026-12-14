"use client";

import { useState } from "react";

export function AssistantOrb() {
  const [pointer, setPointer] = useState({ x: 0, y: 0 });

  return (
    <div
      aria-hidden="true"
      className="assistant-orb mx-auto mb-4"
      onPointerMove={(event) => {
        const bounds = event.currentTarget.getBoundingClientRect();
        setPointer({
          x: ((event.clientX - bounds.left) / bounds.width - 0.5) * 12,
          y: ((event.clientY - bounds.top) / bounds.height - 0.5) * 12,
        });
      }}
      onPointerLeave={() => setPointer({ x: 0, y: 0 })}
      style={{ "--orb-x": `${pointer.x}px`, "--orb-y": `${pointer.y}px` } as React.CSSProperties}
    >
      <span className="assistant-orb__core" />
      <span className="assistant-orb__sheen" />
      <span className="assistant-orb__spark" />
    </div>
  );
}
