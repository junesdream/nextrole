// What guests see. Everything here is invented: no real person, job ad or
// statistic. No imports, so that `node --test` can load this file.

export const EXAMPLE_PROFILE = {
  name: "Alex Example",
  target_role: "Web developer",
  cv_text:
    "Alex Example (invented person)\n" +
    "5 years as an event coordinator: planning, budgets, supplier contact.\n" +
    "Self-taught: small websites with HTML and CSS, first steps in JavaScript.",
  skills: ["HTML", "CSS", "JavaScript", "project planning", "customer communication"],
};

export const EXAMPLE_GAP = {
  occupation: "Web and multimedia developers",
  have: ["HTML", "CSS", "JavaScript"],
  missing: ["TypeScript", "React", "Git"],
  optional_missing: ["SQL", "automated testing"],
  sources: [
    { title: "Example ad A", snippet: "Junior web developer: build pages with React and TypeScript." },
    { title: "Example ad B", snippet: "Frontend role: JavaScript, Git and code reviews in a small team." },
  ],
};

export const EXAMPLE_PLAN = {
  summary: "Start with version control, then add types, then build a small React project.",
  steps: [
    {
      skill: "Git",
      duration_weeks: 2,
      why: "Teams share and review code with it.",
      action: "Put your existing website under version control.",
      deliverables: ["A repository with a readme", "One change made on a branch and merged"],
      evidence: "Example ad B",
    },
    {
      skill: "TypeScript",
      duration_weeks: 3,
      why: "Types catch mistakes before the code runs.",
      action: "Rewrite one of your JavaScript scripts in TypeScript.",
      deliverables: ["A typed script that compiles without errors"],
      evidence: "Example ad A",
    },
    {
      skill: "React",
      duration_weeks: 5,
      why: "The role builds its user interface with it.",
      action: "Build an event sign-up page as a React app.",
      deliverables: ["A form with validation", "A short description for your portfolio"],
      evidence: "Example ad A",
    },
  ],
};

export const EXAMPLE_CHAT = [
  {
    role: "user",
    content: "Which of my experience helps me as a web developer?",
  },
  {
    role: "assistant",
    content:
      "Your project planning and customer communication carry over: developers agree on " +
      "requirements and deadlines too. Show them next to a small website you built yourself.",
  },
  {
    role: "user",
    content: "What should I learn first?",
  },
  {
    role: "assistant",
    content: "Git. It takes little time, and you can use it in every later project.",
  },
];
