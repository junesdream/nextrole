"use client";

import { useEffect, useRef } from "react";

const LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
const CELL = 18;
const FRAME_MS = 90;

// Decorative only. The canvas takes its color from the theme's text color.
export function LetterRain() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let drops: number[] = [];
    let timer: number | undefined;

    function resize() {
      canvas!.width = window.innerWidth;
      canvas!.height = window.innerHeight;
      const rows = canvas!.height / CELL;
      drops = Array.from(
        { length: Math.ceil(canvas!.width / CELL) },
        (_, i) => drops[i] ?? Math.random() * -rows,
      );
    }

    function draw() {
      const { width, height } = canvas!;
      // Fade the old letters to transparent, which works on any background
      context!.globalCompositeOperation = "destination-out";
      context!.fillStyle = "rgba(0, 0, 0, 0.12)";
      context!.fillRect(0, 0, width, height);
      context!.globalCompositeOperation = "source-over";

      context!.fillStyle = getComputedStyle(canvas!).color;
      context!.font = `${CELL - 4}px monospace`;
      drops.forEach((row, column) => {
        const letter = LETTERS[Math.floor(Math.random() * LETTERS.length)];
        context!.fillText(letter, column * CELL, row * CELL);
        const done = row * CELL > height && Math.random() > 0.975;
        drops[column] = done ? 0 : row + 1;
      });
    }

    function update() {
      window.clearInterval(timer);
      context!.clearRect(0, 0, canvas!.width, canvas!.height);
      if (!reducedMotion.matches) timer = window.setInterval(draw, FRAME_MS);
    }

    resize();
    update();
    window.addEventListener("resize", resize);
    reducedMotion.addEventListener("change", update);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("resize", resize);
      reducedMotion.removeEventListener("change", update);
    };
  }, []);

  return (
    <canvas
      ref={ref}
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 -z-10 text-foreground opacity-[0.07] motion-reduce:hidden"
    />
  );
}
