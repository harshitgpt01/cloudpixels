import {mockMode, type Job, type UploadPhase} from './api';
import {ResultActions} from './ResultActions';

export type Phase = 'idle' | UploadPhase | 'uploaded' | 'error';

type Props = {phase: Phase; job: Job | null; statusError: string};

export function StatusPanel({phase, job, statusError}: Props) {
  const active = phase === 'preparing' || phase === 'uploading' || phase === 'mock-processing' ||
    (phase === 'uploaded' && !statusError && (!job || ['awaiting_upload', 'queued', 'processing'].includes(job.status)));
  let title = '', description = '';
  if (statusError) {title = 'Status unavailable'; description = statusError;}
  else if (phase === 'preparing') {title = 'Preparing upload'; description = 'Creating your image job…';}
  else if (phase === 'uploading') {title = 'Uploading image'; description = 'Your image is being uploaded. Please keep this page open.';}
  else if (phase === 'mock-processing') {title = 'Processing image locally'; description = 'Mock mode processes your image in this browser.';}
  else if (phase === 'uploaded' && (!job || job.status === 'awaiting_upload')) {title = mockMode ? 'Image ready' : 'Upload complete'; description = mockMode ? 'Waiting for the mock result…' : 'Your image was uploaded. Waiting for processing to begin…';}
  else if (job?.status === 'queued') {title = 'Upload complete'; description = 'Your image is in the processing queue.';}
  else if (job?.status === 'processing') {title = mockMode ? 'Processing locally' : 'Upload complete'; description = 'Your image is being processed. This can take a little while.';}
  else if (job?.status === 'failed') {title = 'Processing failed'; description = 'Please try another image.';}
  else if (job?.status === 'expired') {title = 'Job expired'; description = 'Upload your image again to create a new job.';}
  else if (phase === 'error') {title = 'Could not start'; description = 'Check the error and try again.';}
  return <section className="card result" aria-live="polite">
    <div className="row-title"><h2>Your results</h2><span>{job?.status.toUpperCase() || (active ? 'IN PROGRESS' : 'READY')}</span></div>
    {title && <div className="progress-state" role="status">{active && <span className="spinner" aria-hidden="true"/>}<div><strong>{title}</strong><p>{description}</p></div></div>}
    {phase === 'idle' && <div className="empty"><div>◇</div><strong>Your images will appear here</strong><p>Once processed, preview and download your variants.</p></div>}
    {job?.status === 'succeeded' && <><p>Status: <strong>Ready to download</strong> · Attempts: {job.attempts}</p><ResultActions key={job.jobId} job={job}/></>}
  </section>;
}
