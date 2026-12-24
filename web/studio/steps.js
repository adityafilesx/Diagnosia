// Non-clinical instructions only. Permissions and tool state come from the
// shared application, including when a capability is unavailable.
export const steps = {
  diagnofast: [
    'Clinic staff choose a department and make an interview link. Check the patient before sharing it.',
    'The patient chooses Hindi or English and reviews the consent request. They can speak or type and correct their answers.',
    'Staff compare the report with the answers. For emergencies, follow the clinic’s usual emergency process immediately.',
  ],
  clinscribe: [
    'Open the patient and check the visit and language. Explain recording and get consent before starting.',
    'Stop recording when the conversation ends. Check speaker labels and correct the transcript.',
    'Compare each flagged statement with its source. Review the whole draft before signing. Signed notes are locked.',
  ],
  lablens: [
    'Check the patient and select a clear report. Use the original PDF or a photo that includes the units and ranges.',
    'Compare names, values, units and sample date against the original. Resolve identity warnings first.',
    'Confirm only after reviewing the results. Review trends with your care team. The chart cannot diagnose a condition.',
  ],
  prescription: [
    'Photograph the whole prescription in good light. Include both sides if needed. Review the consent notice before sending.',
    'Check the image against each name. Leave anything uncertain unticked and ask a clinician or pharmacist.',
    'Read or listen to an explanation of confirmed names in English or Hindi. Follow the prescriber’s original instructions.',
  ],
  referrals: [
    'A clinician chooses the receiving service, clinical question, priority and reply date. Review the permitted documents before sending.',
    'The receiving team responds. Track requests for information and overdue replies separately from scheduled appointments.',
    'The referring clinician reviews the returned outcome before closing the referral. A reply alone does not close it.',
  ],
  discharge: [
    'The team checks the date and destination, assigns each task and reviews outstanding results.',
    'The responsible clinician checks the plan before approval. The family sees the approved checklist.',
    'Use the listed contact if a step is unclear. A request for help is not an acknowledgement. For emergencies, contact local emergency services.',
  ],
};
