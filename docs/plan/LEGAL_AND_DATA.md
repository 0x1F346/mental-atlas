# Legal and data: what must be in place before other people use this

Written 2026-12-26 at the owner's request. A plan and a checklist, not legal advice.
It was written without a lawyer and without checking current law or any provider's
current terms, so every point below is something to confirm, not something confirmed.
The owner's company is Phaistos Industries Ltd. (UK), with the owner as its only employee.

Nothing here blocks the owner testing with their own sessions on their own machine.
All of it matters before a friend or tester puts their own material in.

## 1. Why this app is a special case

- It stores recordings and transcripts of therapy, journals, check-ins, body signals and
  what a person says about their mental health. In UK and EU data protection law that
  is special category data (health), which needs a stronger basis than ordinary
  personal data, normally the person's explicit consent.
- Recordings of therapy hold another person's voice and words: the therapist's. The
  person recording is responsible for having their agreement.
- People named in an atlas (family, partners, colleagues) are third parties who did
  not sign up.
- The app sends material to outside services to be processed (section 4).
- It talks with people about their mental health. It must never present itself as
  therapy, diagnosis or a medical device. The code already holds this line (rule 11: no
  diagnosis; rule 16: the safety check runs first; the bad-day plan).

## 2. The company

1. Check the registered business sector (SIC code) at Companies House and change it at
   the next confirmation statement if it no longer describes what the company does.
   A wrong code is rarely a problem in itself; it is cheap to put right.
2. Register with the Information Commissioner's Office and pay the data protection fee,
   if not already done for the earlier app.
3. Decide who the data controller is: the company. Write that down in the privacy notice.
4. Ask an insurer about cover for a product of this kind before strangers use it.
5. Find a solicitor who works with health and data products for one review before the
   first outside tester (section 8).

## 3. Documents to write

1. **Privacy notice**, in plain words: what is stored, why, where, for how long, who
   else processes it, and the person's rights.
2. **Terms of use**: what the app is and is not (not therapy, not a diagnosis, not for
   emergencies), the minimum age, and what happens to data when an account is closed.
3. **Consent at sign-up**, explicit and separate from the terms, for processing health
   data, and separately for sending it to each kind of outside service.
4. **Data protection impact assessment (DPIA)**. Expected for health data processed at
   scale or with new technology. A written working-through of the risks and what is
   done about each.
5. **Record of processing**: one table of what data, for what purpose, where, how long.
6. **A breach plan**: who does what within 72 hours if data is exposed.
7. **A recording notice** in the app, at the point of recording or upload: "make sure
   your therapist has agreed to be recorded".

## 4. The outside services

Today the app can send material to: a speech-to-text service (ElevenLabs), the language
models (Anthropic), and an embedding service (Voyage, through MongoDB). For each one:

1. A data processing agreement in place with the company.
2. Their retention settings: how long they keep what is sent, and whether zero
   retention can be had (open item 11 in `docs/PROGRESS.md`, never confirmed).
3. Confirmation that what is sent is not used to train their models.
4. Where they process it, and what that means for transfers out of the UK and EU.
5. Listed by name in the privacy notice.

A voice conversation with Ljós, pictures made by a model, payments and hosting would
each add a service to this list. Add it here before building.

## 5. What the app must do

Already built:

- Every table carries `user_id` with row-level security, so one person's data cannot be
  read through another's session.
- A full export of everything, and erase.
- Soft delete, with purge to remove for good.
- Logs never hold transcript text, quotes or model input or output (rule 9).
- A safety check before every reply, and a bad-day plan.

To build before outside testers:

1. The page that says all of this to the user, at sign-up and always reachable
   (roadmap item 14): what is stored, where, which services see what, how long, how to
   export and erase.
2. Consent recorded with its date and the version of the text agreed to, and a way to
   withdraw it.
3. Purge and the edit log: a purged item's name or text can remain in the log's
   "before" values (D-071, still open). For erasure on request this must be settled.
4. Encryption at rest for the database and the stored recordings, and a decision on
   who holds the keys.
5. Access for the people who run the service: who can read a user's data, how that is
   limited and logged. Today there is one person and one machine.
6. Backups: where, how long, and that erase reaches them.
7. A minimum age, enforced at sign-up. Anything for children is its own project with
   its own law (parental consent, the children's code) and is not planned.
8. A therapist seeing a patient's atlas (roadmap item 13): the patient's grant is a
   consent with a date, a scope and a way to take it back, and every read is logged.

## 6. Hosting

Still undecided (M6-T1). When chosen: the region, the provider's agreement, backups,
and who at the provider can reach the data. A UK or EU region is the simple answer.

## 7. What the app says about itself

- Never "therapy", "treatment", "diagnosis" or "clinically proven" in the app, on the
  site or in short videos. A product that claims to diagnose or treat can fall under
  medical device rules.
- Ljós is a companion. Everything he infers is shown as a hypothesis.
- Crisis wording and numbers must be right for the country of the user.
- Testimonials and screenshots must use invented material, never a real atlas.

## 8. Order

1. Now, while only the owner uses it: sections 2.1 and 2.2, and confirm retention with
   the three providers (section 4).
2. Before the first friend: the page and consent (5.1, 5.2), the privacy notice and
   terms, the recording notice, hosting chosen, the DPIA written, encryption at rest,
   D-071 settled, the minimum age.
3. Before strangers or payment: the solicitor's review, insurance, the breach plan, and
   a second look at every claim on the site.

## 9. Open questions for a solicitor

1. Is explicit consent the right basis for everything, including the people named in
   an atlas who did not sign up?
2. What must a user be told about recording a therapy session, and does it differ by
   country?
3. Does anything the app does bring it under medical device rules in the UK or EU?
4. Which countries may testers be in, given where the providers process data?
5. What changes when a therapist or an organisation has an account?
