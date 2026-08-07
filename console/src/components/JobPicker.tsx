/**
 * Job selector. The control job is FIRST.
 *
 * Being able to open on a healthy job and show the console sitting quietly is a
 * real answer to "what is your false positive rate?", and it costs nothing to
 * offer. The backend orders the list; this renders it in the order given rather
 * than sorting, so the decision lives in one place.
 */

import { useEffect, useState } from "react";
import { Button } from "./ui/button";
import { getJobs, type JobSummary } from "@/api";

export function JobPicker({
  value,
  onChange,
}: {
  value: string;
  onChange: (job: string) => void;
}) {
  const [jobs, setJobs] = useState<JobSummary[]>([]);

  useEffect(() => {
    getJobs()
      .then(setJobs)
      .catch(() => {
        // The API may not be up yet. The picker is not load-bearing for the
        // stream itself, so a failure here must not blank the console.
        setJobs([]);
      });
  }, []);

  if (jobs.length === 0) return null;

  return (
    <div className="flex items-center gap-1.5">
      {jobs.map((job) => (
        <Button
          key={job.job_id}
          variant={job.job_id === value ? "selected" : "default"}
          onClick={() => onChange(job.job_id)}
          title={job.note}
        >
          {job.job_id}
          {job.is_control ? <span className="text-fg-tertiary">control</span> : null}
        </Button>
      ))}
    </div>
  );
}
