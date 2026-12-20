import { useEffect, useState } from 'react';
import { api } from './api';
import { PackingBox } from './PackingBox';
import { PickupImpact } from './LodgeGuide';
import { Modal, Notice, statusLabels, units } from './shared';

function OrderItems({ items }) {
  return <ul className="ordered-items">{items.map(item => <li key={item.listingId}>
    <span>{item.title} · {item.size}</span><strong>{units(item.category, item.quantity)}</strong>
  </li>)}</ul>;
}

function ChangeDelivery({ order, close, submit, busy }) {
  const [keep, setKeep] = useState(() => Object.fromEntries(
    order.items.map(item => [item.listingId, String(item.quantity)])
  ));
  const changed = order.items.some(item => keep[item.listingId] !== '' && Number(keep[item.listingId]) < item.quantity);
  return <Modal title="Change delivery quantities" close={close}>
    <p>Enter how many to keep. Set every quantity to zero to cancel the delivery. Removed items become available once they are returned to the lodge.</p>
    <form onSubmit={event => {
      event.preventDefault();
      submit({
        changeId: crypto.randomUUID(),
        previousChangeId: order.deliveryChange?.changeId ?? null,
        keep: Object.fromEntries(Object.entries(keep).map(([id, value]) => [id, Number(value)])),
      });
    }}>
      {order.items.map(item => <label key={item.listingId}>Keep quantity for {item.title} · {item.size}
        <input type="number" min="0" max={item.quantity} step="1" required disabled={busy}
          value={keep[item.listingId]} onChange={event => {
            const {value} = event.target;
            setKeep(previous => ({...previous, [item.listingId]:value}));
          }} />
      </label>)}
      <div className="button-row">
        <button type="button" className="secondary" onClick={close}>Go back</button>
        <button className="primary" disabled={busy || !changed}>Request change</button>
      </div>
    </form>
  </Modal>;
}

function CountReturn({ change, close, submit, busy }) {
  const [counts, setCounts] = useState({});
  return <Modal title="Count returned items" close={close}>
    <p>Count each item at the lodge and enter the quantity you received. Enter zero for an item that did not arrive.</p>
    <form onSubmit={event => {
      event.preventDefault();
      submit({
        changeId: change.changeId, receiptId: change.receiptId,
        counts: Object.fromEntries(change.itemsToCount.map(({listingId}) => [listingId, Number(counts[listingId])])),
      });
    }}>
      {change.itemsToCount.map(item => <label key={item.listingId}>
        {['GLOVES','SOCKS'].includes(item.category) ? 'Pairs received' : 'Quantity received'} for {item.title} · {item.size}
        <input type="number" min="0" max="10000" step="1" required disabled={busy}
          value={counts[item.listingId] ?? ''} onChange={event => {
            const {value} = event.target;
            setCounts(previous => ({...previous, [item.listingId]:value}));
          }} />
      </label>)}
      <div className="button-row">
        <button type="button" className="secondary" onClick={close}>Go back</button>
        <button className="primary" disabled={busy}>Submit count</button>
      </div>
    </form>
  </Modal>;
}

function ReturnDispute({ change, close, submit, busy }) {
  return <Modal title="Restock and report discrepancy" close={close}>
    <p>Confirm these are your physical counts. Returned units that belong to this order go back into stock. Missing or extra units are flagged for lodge review.</p>
    <OrderItems items={change.itemsToCount.map(item => ({
      ...item, quantity: change.submittedCounts[item.listingId],
    }))} />
    <form onSubmit={event => {
      event.preventDefault();
      submit({changeId: change.changeId, receiptId: change.receiptId, note: new FormData(event.currentTarget).get('note')});
    }}>
      <label>Discrepancy notes<textarea name="note" required maxLength="500" rows="3" /></label>
      <div className="button-row">
        <button type="button" className="secondary" onClick={close}>Go back</button>
        <button className="primary" disabled={busy}>Restock and file dispute</button>
      </div>
    </form>
  </Modal>;
}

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
  const returnChange = order?.deliveryChange;
  const assigned = volunteer && order?.handoffVolunteerId === profile.userId;
  const canCount = volunteer && !assigned && order?.status === 'RETURN_PENDING'
    && returnChange?.receiptId && !returnChange.countMismatch;
  const canReportDispute = order?.status === 'RETURN_PENDING' && returnChange?.canReportDispute;
  const travelling = order?.status === 'OUT_FOR_DELIVERY';
  const canVerify = (travelling || order?.status === 'HANDOFF_IN_PROGRESS') && !order?.issue;
  const currentCode = code?.changeId === (returnChange?.changeId ?? null) ? code : null;

  async function load() {
    try { setOrders((await api(token, '/orders')).orders); }
    finally { setLoading(false); }
  }

  async function select(id) {
    setCode(null); setInput(''); setReason(''); setError(''); setDialog('');
    try { setOrder(await api(token, '/orders/' + id)); }
    catch (failure) { setError(failure.message); }
  }

  useEffect(() => {
    load().catch(failure => setError(failure.message));
    if (recentOrder) select(recentOrder);
  }, [token, recentOrder]);

  useEffect(() => {
    if (busy || !orderId || ['COLLECTED','CANCELLED'].includes(order?.status)) return;
    let current = true;
    const timer = setInterval(() => api(token, '/orders/' + orderId)
      .then(next => {
        if (!current) return;
        if (next.status !== order.status || next.deliveryChange?.changeId !== returnChange?.changeId
            || next.deliveryChange?.receiptId !== returnChange?.receiptId
            || next.deliveryChange?.countMismatch !== returnChange?.countMismatch) {
          setDialog('');
          setInput('');
        }
        setOrder(previous => previous?.orderId === orderId ? next : previous);
        setOrders(previous => previous.map(item => item.orderId === next.orderId ? next : item));
      })
      .catch(() => {}), 2500);
    return () => { current = false; clearInterval(timer); };
  }, [busy, token, orderId, order?.status, returnChange?.changeId, returnChange?.receiptId, returnChange?.countMismatch]);

  async function act(action, body) {
    setBusy(true); setError('');
    try {
      const result = await api(token, '/orders/' + orderId + '/' + action, 'POST', body);
      if (action === 'pickup-code') setCode({...result, changeId: returnChange?.changeId ?? null});
      else {
        setOrder(result);
        if (action === 'confirm-return') setInput('');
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
    <div className="section-heading"><div><h1>{volunteer ? 'Pickup orders' : 'My orders'}</h1><p>{volunteer ? 'Find orders for lodge pickup or delivery.' : 'Track reservations, deliveries, and returns.'}</p></div>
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
        {order.items.length > 0 && <OrderItems items={order.items} />}
        {order.status === 'CANCELLED' && returnChange?.returnedAt && order.originalItems &&
          <><h3>Originally reserved</h3><OrderItems items={order.originalItems} /></>}
        <div className="pickup"><strong>{order.pickup.name}</strong><p>{order.pickup.address} · {order.pickup.pickupHours}</p>
          <p>{order.deliveryStartedAt ? 'Collection and return point for this delivery.' : order.pickup.pickupInstructions}</p></div>
        {order.issue && <Notice error>Pickup issue reported: {order.issue.reason}</Notice>}
        {order.status === 'READY_FOR_PICKUP' && <div className="button-row">
          {volunteer ? <>
            <button className="primary" disabled={busy} onClick={() => act('handoff')}>Start handoff</button>
            <button className="secondary" disabled={busy} onClick={() => setDialog('delivery')}>Start delivery</button>
          </>
            : <button className="danger-outline" onClick={() => setDialog('cancel')}>Cancel order</button>}
        </div>}
        {order.status === 'RETURN_PENDING' && <section className="pickup">
          <h3>{returnChange.returns ? 'Items to bring back' : 'Items to count'}</h3>
          <p>Supplies stay reserved until a second volunteer counts them or files a discrepancy for the return.</p>
          {returnChange.returns && <OrderItems items={returnChange.returns} />}
          {returnChange.itemsToCount && <ul className="ordered-items">{returnChange.itemsToCount.map(item =>
            <li key={item.listingId}>{item.title} · {item.size}</li>)}</ul>}
          {returnChange.countMismatch
            ? <Notice error>The count did not match. Request a recount or have the volunteer who counted the return file a discrepancy.</Notice>
            : <p>{returnChange.receiptId ? 'Waiting for the lodge volunteer’s count.' : 'Waiting for the assigned volunteer to bring the items back.'}</p>}
          {assigned && (!returnChange.receiptId || returnChange.countMismatch) &&
            <button className="primary" disabled={busy} onClick={() => setDialog('return')}>
              {returnChange.countMismatch ? 'Ready for recount' : 'Mark items brought back'}
            </button>}
          {canCount && <button className="primary" disabled={busy} onClick={() => setDialog('count')}>Count return</button>}
          {canReportDispute && <button className="primary" disabled={busy} onClick={() => setDialog('return-dispute')}>Report return discrepancy</button>}
        </section>}
        {returnChange?.disputeReported
          ? <Notice>The returned items were restocked and the lodge is reviewing the discrepancy.</Notice>
          : returnChange?.returnedAt && (order.status === 'CANCELLED'
          ? <Notice>All items were returned to the lodge. This delivery was cancelled.</Notice>
          : <Notice>The return is complete. The item list shows the remaining delivery quantities.</Notice>)}
        {order.returnDisputes?.map(dispute => <section className="pickup" key={dispute.receiptId}>
          <h3>Open return dispute</h3>
          <p>Delivery volunteer: {dispute.deliveryVolunteerName} · Counted by: {dispute.reportedByName}</p>
          <ul className="ordered-items">{dispute.lines.map(line => <li key={line.listingId}>
            <span>{line.title} · {line.size}</span>
            <strong>{units(line.category, line.receivedQuantity)} restocked
              {line.missingQuantity > 0 && ' · ' + units(line.category, line.missingQuantity) + ' missing'}
              {line.excessQuantity > 0 && ' · ' + units(line.category, line.excessQuantity) + ' extra for review'}</strong>
          </li>)}</ul>
          <p>{dispute.note}</p>
        </section>)}
        {canVerify && (volunteer
          ? assigned
            ? <form className="pickup-form" onSubmit={e => {e.preventDefault(); act('verify-pickup',{ code: input });}}>
              <label>Pickup code<input autoComplete="off" inputMode="numeric" pattern="[0-9]{6}" required maxLength="6" value={input} onChange={e => setInput(e.target.value)} /></label>
              <button className="primary" disabled={busy}>Verify pickup</button>
            </form>
            : <Notice>A volunteer has already claimed this handoff.</Notice>
          : <div className="pickup-form">
            <p>Check the items and quantities before sharing a pickup code.</p>
            {currentCode && <div className="pickup-code"><strong>{currentCode.code}</strong><span>Valid until {new Date(currentCode.expiresAt * 1000).toLocaleTimeString()}</span></div>}
            <div className="button-row"><button className="primary" disabled={busy} onClick={() => act('pickup-code')}>{currentCode ? 'Request a new code' : 'Get pickup code'}</button>
              {travelling && <button className="secondary" disabled={busy} onClick={() => setDialog('change')}>Change delivery</button>}
              <button className="secondary" onClick={() => setDialog('issue')}>Report an issue</button></div>
          </div>)}
      </section>}
    </div>
    {dialog === 'delivery' && order?.status === 'READY_FOR_PICKUP' && <Modal title="Start delivery?" close={() => setDialog('')}>
      <p>Confirm you have the listed items before leaving the lodge. The supplies will stay reserved for this shelter.</p>
      <div className="button-row"><button className="secondary" autoFocus onClick={() => setDialog('')}>Go back</button>
        <button className="primary" disabled={busy} onClick={() => act('start-delivery')}>Confirm departure</button></div>
    </Modal>}
    {dialog === 'change' && travelling && canVerify && <ChangeDelivery key={returnChange?.changeId || orderId}
      order={order} busy={busy} close={() => setDialog('')} submit={body => act('change-delivery',body)} />}
    {dialog === 'return' && assigned && order?.status === 'RETURN_PENDING' && <Modal title="Are the items back at the lodge?" close={() => setDialog('')}>
      <p>Hand these items to another lodge volunteer for an independent count.</p>
      <OrderItems items={returnChange.returns} />
      <div className="button-row"><button className="secondary" autoFocus onClick={() => setDialog('')}>Go back</button>
        <button className="primary" disabled={busy} onClick={() => act('return-arrived',{
          changeId:returnChange.changeId, receiptId:crypto.randomUUID(), previousReceiptId:returnChange.receiptId,
        })}>Send for counting</button></div>
    </Modal>}
    {dialog === 'count' && canCount && <CountReturn key={returnChange.receiptId} change={returnChange} busy={busy}
      close={() => setDialog('')} submit={body => act('confirm-return',body)} />}
    {dialog === 'return-dispute' && canReportDispute && <ReturnDispute change={returnChange} busy={busy}
      close={() => setDialog('')} submit={body => act('report-return-dispute',body)} />}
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
