import { defineCollection, z } from 'astro:content';

// Every page type that carries a claim also carries the evidence for it:
// when it was tested, against which version, and where the raw data lives.
// Making those required fields means a page cannot ship without them.
const testedFields = {
  title: z.string(),
  description: z.string(),
  testedOn: z.coerce.date(),
  lastReviewed: z.coerce.date(),
  rawData: z.string().describe('path to the raw result file backing this page'),
};

const platforms = defineCollection({
  type: 'content',
  schema: z.object({
    ...testedFields,
    // `slug` is reserved by Astro, so the identifier that ties a profile to its
    // row in the results file is named explicitly. It must match the platform
    // name used by the harness, or the page would render another platform's
    // numbers under this one's heading.
    platformId: z.string(),
    name: z.string(),
    // The one line a reader scanning the ranking will actually read. Required,
    // because a comparison table that shows only numbers makes the reader do
    // the comparing — which is the job the site exists to do for them.
    verdict: z.string().max(90),
    bestForShort: z.string().max(40),
    version: z.string(),
    license: z.string(),
    licenseAllowsSaaS: z.boolean(),
    repoUrl: z.string().url(),
    docsUrl: z.string().url(),
    // Measured, not claimed. Null means the run could not observe it, which is
    // different from zero and is rendered differently.
    containers: z.number().nullable(),
    idleMemoryMb: z.number().nullable(),
    peakMemoryMb: z.number().nullable(),
    secondsToReady: z.number().nullable(),
    parsingRate: z.number().nullable(),
    parsingExact: z.boolean().default(true),
    retrievalRate: z.number().nullable(),
    latencyP50Ms: z.number().nullable(),
    strengths: z.array(z.string()),
    limitations: z.array(z.string()),
    bestFor: z.array(z.string()),
    notFor: z.array(z.string()),
  }),
});

const comparisons = defineCollection({
  type: 'content',
  schema: z.object({
    ...testedFields,
    a: z.string(),
    b: z.string(),
    verdict: z.string().describe('one sentence, stated up front'),
    pickA: z.array(z.string()),
    pickB: z.array(z.string()),
  }),
});

const useCases = defineCollection({
  type: 'content',
  schema: z.object({
    ...testedFields,
    recommended: z.string(),
    runnersUp: z.array(z.string()),
    criteria: z.array(z.string()),
    // Required, not optional. A recommendation without its boundary is advice
    // that will eventually be applied where it does not hold, and the page
    // should not be publishable without stating where that is.
    notWhen: z.array(z.string()),
  }),
});

const guides = defineCollection({
  type: 'content',
  schema: z.object({
    ...testedFields,
  }),
});

export const collections = { platforms, comparisons, useCases, guides };
