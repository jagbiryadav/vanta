"use client";

import { useEffect } from "react";

export function LandingMotion() {
  useEffect(() => {
    let cleanup = () => {};
    let disposed = false;

    async function initMotion() {
      const [{ default: Lenis }, { default: gsap }, { ScrollTrigger }] = await Promise.all([
        import("lenis"),
        import("gsap"),
        import("gsap/ScrollTrigger")
      ]);

      if (disposed) return;

      const lenis = new Lenis({
        duration: 1.1,
        smoothWheel: true,
        wheelMultiplier: 0.9
      });

      let raf = 0;
      const tick = (time: number) => {
        lenis.raf(time);
        raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);

      gsap.registerPlugin(ScrollTrigger);
      const items = gsap.utils.toArray<HTMLElement>(".reveal");
      const animations = items.map((item) =>
        gsap.fromTo(
          item,
          { autoAlpha: 0, y: 22 },
          {
            autoAlpha: 1,
            y: 0,
            duration: 0.8,
            ease: "power3.out",
            scrollTrigger: {
              trigger: item,
              start: "top 86%",
              once: true
            }
          }
        )
      );

      cleanup = () => {
        cancelAnimationFrame(raf);
        animations.forEach((animation) => animation.kill());
        ScrollTrigger.getAll().forEach((trigger) => trigger.kill());
        lenis.destroy();
      };
    }

    initMotion();

    return () => {
      disposed = true;
      cleanup();
    };
  }, []);

  return null;
}
