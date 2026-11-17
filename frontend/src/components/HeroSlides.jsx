import { useEffect, useRef, useState } from "react";
import { sized, srcSet } from "../lib/img";

const HOLD = 6000; // ms each picture stays on screen

// Full-size pictures that wipe in on a mountain-shaped edge while slowly zooming.
export default function HeroSlides({ images }) {
  const [index, setIndex] = useState(0);
  const [previous, setPrevious] = useState(null);
  const [paused, setPaused] = useState(() => matchMedia("(prefers-reduced-motion: reduce)").matches);
  const touchX = useRef(null);
  const seen = useRef(new Set()); // slides already fetched stay in the page
  const many = images.length > 1;

  const go = (next) => {
    const to = (next + images.length) % images.length;
    if (to === index) return;
    setPrevious(index);
    setIndex(to);
  };

  useEffect(() => {
    if (!many || paused) return;
    const timer = setTimeout(() => go(index + 1), HOLD);
    return () => clearTimeout(timer);
  }); // restarts after every change, so a tap always gets a full turn

  const swipeEnd = (e) => {
    if (touchX.current === null) return;
    const moved = e.changedTouches[0].clientX - touchX.current;
    touchX.current = null;
    if (Math.abs(moved) > 40) go(index + (moved < 0 ? 1 : -1));
  };

  return (
    <>
      <div className="slides" onTouchStart={(e) => { touchX.current = e.touches[0].clientX; }} onTouchEnd={swipeEnd}>
        {images.map((img, i) => {
          const near = i === index || i === previous || i === (index + 1) % images.length;
          if (!near && !seen.current.has(i)) return null; // not needed yet: don't download it
          seen.current.add(i);
          return (
            <img key={img.id} src={sized(img.url, 1920)} srcSet={srcSet(img.url)} sizes="100vw" alt="" decoding="async"
              className={`slide ${i === index ? "is-on" : i === previous ? "is-off" : ""}`} fetchPriority={i === index ? "high" : "low"} />
          );
        })}
      </div>
      {many && (
        <div className="slidebar">
          <div className="slidebar__steps" role="group" aria-label="Choose a picture">
            {images.map((img, i) => (
              <button key={img.id} className={`slidebar__step ${i === index ? "is-on" : ""}`} aria-label={`Picture ${i + 1} of ${images.length}`} aria-current={i === index} onClick={() => go(i)}>
                <span style={i === index && !paused ? { animationDuration: `${HOLD}ms` } : undefined} key={i === index ? `on-${index}` : "off"} />
              </button>
            ))}
          </div>
          <button className="slidebar__pause" aria-label={paused ? "Play pictures" : "Pause pictures"} onClick={() => setPaused((p) => !p)}>
            <svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor" aria-hidden="true">{paused ? <path d="M8 5v14l11-7z" /> : <path d="M7 5h4v14H7zM13 5h4v14h-4z" />}</svg>
          </button>
        </div>
      )}
    </>
  );
}
