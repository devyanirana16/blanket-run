import { useEffect, useRef } from 'react';

export const categories = {
  BLANKET: 'Blankets', JACKET: 'Jackets', SWEATER: 'Sweaters', CAP: 'Caps',
  GLOVES: 'Gloves', SOCKS: 'Socks', OTHER: 'Other',
};

export function units(category, value) {
  if (category === 'GLOVES' || category === 'SOCKS') return value === 1 ? '1 pair' : value + ' pairs';
  return String(value);
}

export const statusLabels = {
  READY_FOR_PICKUP: 'Ready for pickup', HANDOFF_IN_PROGRESS: 'Handoff in progress',
  OUT_FOR_DELIVERY: 'Out for delivery', RETURN_PENDING: 'Return pending',
  COLLECTED: 'Collected', CANCELLED: 'Cancelled', DRAFT: 'Draft', PUBLISHED: 'Published',
};

export function Notice({ children, error = false }) {
  return children ? <p className={'notice' + (error ? ' error' : '')} role={error ? 'alert' : 'status'}>{children}</p> : null;
}

export function Modal({ title, children, close }) {
  const dialog = useRef(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  return <dialog ref={dialog} className="modal" aria-label={title} onCancel={event => { event.preventDefault(); close(); }}>
    <h2>{title}</h2>{children}
  </dialog>;
}
