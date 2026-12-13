import {useState} from 'react';
import {api, type Job, type Variant} from './api';

export function ResultActions({job}: {job: Job}) {
  const [variant,setVariant] = useState<Variant>('thumbnail');
  const [preview,setPreview] = useState('');
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  async function act(action:'preview'|'download') {
    setError('');setBusy(true);
    try {
      const url=await api.download(job.jobId,variant,action==='download');
      if (action==='preview') setPreview(url);
      else {const link=document.createElement('a');link.href=url;link.download=`cloudpixels-${variant}`;link.click();}
    } catch (e) {setError(e instanceof Error ? e.message : 'This image may have expired.');}
    finally {setBusy(false);}
  }
  return <div className="result-actions">
    {job.outputs.custom && <label>Output <select value={variant} onChange={e=>{setVariant(e.target.value as Variant);setPreview('');setError('');}}><option value="thumbnail">Thumbnail</option><option value="custom">Custom resize</option></select></label>}
    <div className="action-buttons"><button type="button" disabled={busy} onClick={()=>void act('preview')}>Preview</button><button type="button" disabled={busy} onClick={()=>void act('download')}>Download</button></div>
    {error && <p className="error" role="alert">{error}</p>}
    {preview && <img className="result-preview" src={preview} alt={`${variant === 'thumbnail'?'Thumbnail':'Custom resize'} preview`} onError={()=>{setPreview('');setError('Preview unavailable. The image or link may have expired.');}}/>}
  </div>;
}
