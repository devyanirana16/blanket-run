import { useEffect, useRef, useState } from 'react';

const celebrationEvent='blanket-run:donation-published';

// This leaf mounts only when the existing publish-success notice is rendered.
export function DonationCelebration() {
  useEffect(()=>{ window.dispatchEvent(new Event(celebrationEvent)); },[]);
  return null;
}

export function WinterScene() {
  const canvas=useRef(null), backdrop=useRef(null), controller=useRef(null);
  const [ready,setReady]=useState(false);
  const [paused,setPaused]=useState(()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const motion=useRef(paused);
  useEffect(()=>{
    motion.current=paused;
    controller.current?.setPaused(paused);
  },[paused]);
  useEffect(()=>{
    const surface=canvas.current, preference=window.matchMedia('(prefers-reduced-motion: reduce)');
    let active=true, generation=0, flashTimer;
    function fallback(){
      controller.current?.suspend();
      if(active) setReady(false);
    }
    async function start(){
      const attempt=++generation;
      try{
        const {createValley}=await import('./valley');
        if(!active || attempt!==generation) return;
        controller.current?.dispose(); controller.current=null;
        const valley=createValley(surface,fallback);
        controller.current=valley;
        valley.setPaused(motion.current);
        setReady(true);
      } catch { if(active && attempt===generation) fallback(); }
    }
    function lost(event){ event.preventDefault(); ++generation; fallback(); }
    function restored(){ queueMicrotask(()=>{if(active) start();}); }
    function celebrate(){
      controller.current?.celebrate();
      if(motion.current) return;
      backdrop.current.dataset.celebrating='true';
      clearTimeout(flashTimer);
      flashTimer=window.setTimeout(()=>{if(backdrop.current) delete backdrop.current.dataset.celebrating;},1600);
    }
    function changePreference(event){ setPaused(event.matches); }
    surface.addEventListener('webglcontextlost',lost);
    surface.addEventListener('webglcontextrestored',restored);
    window.addEventListener(celebrationEvent,celebrate);
    preference.addEventListener('change',changePreference);
    start();
    return ()=>{
      active=false; ++generation; clearTimeout(flashTimer);
      surface.removeEventListener('webglcontextlost',lost);
      surface.removeEventListener('webglcontextrestored',restored);
      window.removeEventListener(celebrationEvent,celebrate);
      preference.removeEventListener('change',changePreference);
      controller.current?.dispose(); controller.current=null;
    };
  },[]);
  return <>
    <div ref={backdrop} className="winter-backdrop" data-live={ready} aria-hidden="true">
      <canvas ref={canvas} /><div className="winter-veil" />
    </div>
    {ready && <button type="button" className="scene-toggle" aria-label={paused?'Play scenery':'Pause scenery'}
      title={paused?'Play scenery':'Pause scenery'} onClick={()=>setPaused(value=>!value)}>
      <span className={paused?'play-mark':'pause-mark'} aria-hidden="true" />
    </button>}
  </>;
}
