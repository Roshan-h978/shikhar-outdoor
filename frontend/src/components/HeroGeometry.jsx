import "../styles/geometry.css";

// Line drawing behind the hero jacket: ridges that draw in, rings that orbit, triangles that drift.
const RIDGES = [
  "M0 640L180 520L300 590L460 400L560 480L700 300L830 450L960 360L1120 520L1260 430L1440 560",
  "M700 300L640 470L720 560L830 450M700 300L720 560M460 400L500 560L620 560L560 480M960 360L1000 540L1120 520M960 360L900 500L1000 540",
  "M0 780L220 660L380 740L620 560L760 680L980 540L1180 700L1440 620",
];
const TICKS = Array.from({ length: 21 }, (_, i) => 140 + i * 30);

export default function HeroGeometry() {
  return (
    <svg className="geo" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      {RIDGES.map((d, i) => <path key={d} className="geo__ridge" d={d} pathLength="1" style={{ "--i": i }} />)}
      <circle className="geo__ring" cx="500" cy="480" r="300" />
      <circle className="geo__ring geo__ring--dash" cx="500" cy="480" r="370" />
      <g className="geo__orbit"><circle cx="870" cy="480" r="6" /></g>
      <g className="geo__ticks">{TICKS.map((y, i) => <line key={y} x1={i % 5 ? 1418 : 1402} x2="1430" y1={y} y2={y} />)}</g>
      <polygon className="geo__tri" points="1180,150 1216,212 1144,212" />
      <polygon className="geo__tri geo__tri--b" points="1020,700 1044,742 996,742" />
      <polygon className="geo__tri geo__tri--c" points="150,180 170,214 130,214" />
    </svg>
  );
}
