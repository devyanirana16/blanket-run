import './packing-box.css';

export function PackingBox({ packed = false }) {
  return <span className={packed ? 'packing-box packing-box--packed' : 'packing-box'} aria-hidden="true">
    <span className="packing-piece packing-blanket" />
    <span className="packing-piece packing-hat" />
    <span className="packing-front" />
    <span className="packing-flaps" />
    {packed && <span className="packing-lid" />}
  </span>;
}
