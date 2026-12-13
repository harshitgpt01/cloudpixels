import {useEffect, useState} from 'react';
import {api, type Job, type Variant} from './api';

function ImageCard({job}: {job: Job}) {
  const [previews, setPreviews] = useState<Partial<Record<Variant,string>>>({});
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    if (job.status === 'succeeded') {
      (Object.keys(job.outputs) as Variant[]).forEach(variant => {
        api.download(job.jobId, variant).then(url => {if (active) setPreviews(old => ({...old, [variant]:url}));}).catch(() => {if (active) setError('Preview unavailable or expired');});
      });
    }
    return () => {active = false;};
  }, [job]);
  async function download(variant: Variant) {
    try {
      setError('');
      const url = await api.download(job.jobId, variant, true);
      const link = document.createElement('a'); link.href = url; link.download = variant; link.click();
    } catch (e) {setError(e instanceof Error ? e.message : 'Download unavailable');}
  }
  return <article className="library-item">
    {previews.thumbnail ? <div className="library-previews">{(Object.keys(previews) as Variant[]).map(variant => <img key={variant} src={previews[variant]} alt={variant === 'thumbnail' ? 'Thumbnail preview' : 'Custom resize preview'} onError={()=>setError('Preview unavailable or expired')}/>)}</div> : <div className="library-placeholder">{job.status === 'expired' ? 'Expired' : 'No preview yet'}</div>}
    <div><strong>{new Date(job.createdAt * 1000).toLocaleString()}</strong><p>Status: {job.status.replace('_', ' ')}</p>
      {job.status === 'expired' && <p>These outputs are no longer available.</p>}
      {job.status === 'succeeded' && (Object.keys(job.outputs) as Variant[]).map(v => <button className="download-button" key={v} onClick={() => void download(v)}>Download {v === 'thumbnail' ? 'thumbnail' : 'custom resize'} ↓</button>)}
      {error && <p role="alert" className="error">{error}</p>}</div>
  </article>;
}

export function Library() {
  const [jobs,setJobs] = useState<Job[]>([]), [cursor,setCursor] = useState<string|null>(null), [busy,setBusy] = useState(true), [error,setError] = useState('');
  async function load(next?: string) {
    setBusy(true); setError('');
    try {const result=await api.list(next); setJobs(old=>next ? [...old,...result.jobs] : result.jobs); setCursor(result.nextCursor);}
    catch(e) {setError(e instanceof Error ? e.message : 'Unable to load images');}
    finally {setBusy(false);}
  }
  useEffect(()=>{void load();},[]);
  return <section className="card library"><div className="row-title"><h2>My Images</h2><span>YOUR LIBRARY</span></div><p>Images are available according to their retention period.</p>
    {error && <p role="alert" className="error">{error}</p>}
    {!busy && !jobs.length && !error && <div className="empty"><strong>No images yet</strong><p>Upload an image to see it here.</p></div>}
    {jobs.map(job=><ImageCard key={job.jobId} job={job}/>)}
    {busy && <p role="status">Loading images…</p>}
    {cursor && !busy && <button onClick={()=>void load(cursor)}>Load more</button>}
  </section>;
}
