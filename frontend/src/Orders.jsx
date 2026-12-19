import { useEffect, useState } from 'react';
import { api } from './api';
import { PackingBox } from './PackingBox';
import { PickupImpact } from './LodgeGuide';
import { Modal, Notice, statusLabels, units } from './shared';

export function Orders({ token, profile, recentOrder }) {
  const volunteer = profile.role === 'VOLUNTEER';
  const [orders, setOrders] = useState([]);
  const [order, setOrder] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [dialog, setDialog] = useState('');
  const [code, setCode] = useState(null);
  const [input, setInput] = useState('');
  const [reason, setReason] = useState('');
  const [reference, setReference] = useState('');

  const orderId = order?.orderId;

  async function load() {
    try { setOrders((await api(token, '/orders')).orders); }
    finally { setLoading(false); }
  }

  async function select(id) {
    setCode(null); setInput(''); setReason(''); setError('');
    try { setOrder(await api(token, '/orders/' + id)); }
    catch (failure) { setError(failure.message); }
  }

  useEffect(() => {
    load().catch(failure => setError(failure.message));
    if (recentOrder) select(recentOrder);
  }, [token, recentOrder]);

  useEffect(() => {
    if (!orderId || ['COLLECTED','CANCELLED'].includes(order?.status)) return;
    let current = true;
    const timer = setInterval(() => api(token, '/orders/' + orderId)
      .then(next => {if (current) setOrder(previous => previous?.orderId === orderId ? next : previous);})
      .catch(() => {}), 2500);
    return () => { current = false; clearInterval(timer); };
  }, [token, orderId, order?.status]);

  async function act(action, body) {
    setBusy(true); setError('');
    try {
      const result = await api(token, '/orders/' + orderId + '/' + action, 'POST', body);
      if (action === 'pickup-code') setCode(result);
      else {
        setOrder(result);
        setOrders(previous => previous.map(item => item.orderId === result.orderId ? result : item));
        setDialog('');
      }
    } catch (failure) {
      setError(failure.message);
      setDialog('');
      const latest = await api(token, '/orders/' + orderId).catch(() => null);
      if (latest) setOrder(latest);
    } finally { setBusy(false); }
  }

  const filtered = orders.filter(item => item.orderReference.toLowerCase().includes(reference.toLowerCase()));
  return <>
    <div className="section-heading"><div><h1>{volunteer ? 'Pickup orders' : 'My orders'}</h1><p>{volunteer ? 'Find the shelter’s order reference at the counter.' : 'Track reservations and confirm what you collect.'}</p></div>
    <button className="secondary" onClick={() => {load().catch(e => setError(e.message)); if (orderId) select(orderId);}}>Refresh</button></div>
    <Notice error>{error}</Notice>
    <PickupImpact orders={orders} loading={loading} volunteer={volunteer} />
    <div className="split">
      <div className="order-list">
        {volunteer && <label>Order reference<input value={reference} onChange={e => setReference(e.target.value)} placeholder="BR-…" /></label>}
        {loading && <p role="status">Loading orders…</p>}
        {!loading && !filtered.length && <div className="empty">No orders to display.</div>}
        {filtered.map(item => <button type="button" key={item.orderId} onClick={() => select(item.orderId)}
          className={'order-entry' + (item.orderId === orderId ? ' active' : '')} data-status={item.status}>
          <strong>{item.orderReference}</strong><span>{volunteer ? item.shelterName + ' · ' : ''}{statusLabels[item.status]}</span>
        </button>)}
      </div>
      {order && <section className="panel order-detail">
        {order.orderId === recentOrder && order.status === 'READY_FOR_PICKUP' && <PackingBox packed />}
        <span className="tag order-status" data-status={order.status}>{statusLabels[order.status]}</span><h2>{order.orderReference}</h2><p>{order.shelterName}</p>
        <ul className="ordered-items">{order.items.map(item => <li key={item.listingId}><span>{item.title} · {item.size}</span><strong>{units(item.category,item.quantity)}</strong></li>)}</ul>
        <div className="pickup"><strong>{order.pickup.name}</strong><p>{order.pickup.address} · {order.pickup.pickupHours}</p><p>{order.pickup.pickupInstructions}</p></div>
        {order.issue && <Notice error>Pickup issue reported: {order.issue.reason}</Notice>}
        {order.status === 'READY_FOR_PICKUP' && <div className="button-row">
          {volunteer ? <button className="primary" disabled={busy} onClick={() => act('handoff')}>Start handoff</button>
            : <button className="danger-outline" onClick={() => setDialog('cancel')}>Cancel order</button>}
        </div>}
        {order.status === 'HANDOFF_IN_PROGRESS' && !order.issue && (volunteer
          ? order.handoffVolunteerId === profile.userId
            ? <form className="pickup-form" onSubmit={e => {e.preventDefault(); act('verify-pickup',{ code: input });}}>
              <label>Pickup code<input autoComplete="off" inputMode="numeric" pattern="[0-9]{6}" required maxLength="6" value={input} onChange={e => setInput(e.target.value)} /></label>
              <button className="primary" disabled={busy}>Verify pickup</button>
            </form>
            : <Notice>A volunteer has already claimed this handoff.</Notice>
          : <div className="pickup-form">
            <p>Check the items and quantities before sharing a pickup code.</p>
            {code && <div className="pickup-code"><strong>{code.code}</strong><span>Valid until {new Date(code.expiresAt * 1000).toLocaleTimeString()}</span></div>}
            <div className="button-row"><button className="primary" disabled={busy} onClick={() => act('pickup-code')}>{code ? 'Request a new code' : 'Get pickup code'}</button>
              <button className="secondary" onClick={() => setDialog('issue')}>Report an issue</button></div>
          </div>)}
      </section>}
    </div>
    {dialog === 'cancel' && order && <Modal title="Cancel this order?" close={() => setDialog('')}>
      <img className="cancel-reindeer" alt="" src="/images/sad-reindeer.jpg" onError={e => { e.currentTarget.hidden = true; }}/>
      <p>Your reserved items will become available for other shelters.</p>
      <div className="button-row"><button className="secondary" autoFocus onClick={() => setDialog('')}>No, keep order</button>
      <button className="danger" disabled={busy} onClick={() => act('cancel')}>Yes, cancel order</button></div>
    </Modal>}
    {dialog === 'issue' && order && <Modal title="Report a pickup issue" close={() => setDialog('')}><form onSubmit={e => {e.preventDefault(); act('issue',{reason});}}>
      <label>What happened?<textarea autoFocus maxLength="500" required value={reason} onChange={e => setReason(e.target.value)} /></label>
      <div className="button-row"><button type="button" className="secondary" onClick={() => setDialog('')}>Go back</button><button className="primary" disabled={busy}>Submit issue</button></div>
    </form></Modal>}
  </>;
}
