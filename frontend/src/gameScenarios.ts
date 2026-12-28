export const gameTracks = [
  { id: "road", title: "Road decisions", summary: "Phones, seat belts, wet roads, and getting home safely." },
  { id: "home", title: "Home and natural hazards", summary: "Fire alarms, escape plans, floodwater, and earthquakes." },
  { id: "help", title: "Getting help", summary: "Emergency calls, pickup locations, and personal safety." },
] as const;

type Option = { text: string; outcome: string; safe?: true };

export type Scenario = {
  id: string;
  track: (typeof gameTracks)[number]["id"];
  title: string;
  scene: string;
  options: [Option, Option, Option];
  lesson: string;
  source: readonly [string, string];
};

const roadSource = ["NHTSA safe driving guidance", "https://www.nhtsa.gov/ten-tips-for-safe-driving"] as const;
const fireSource = ["U.S. Fire Administration escape plans", "https://www.usfa.fema.gov/prevention/home-fires/prepare-for-fire/home-fire-escape-plans/index.html"] as const;
const emergencySource = ["India’s 112 emergency response guidance", "https://www.police.sikkim.gov.in/visitor/erss"] as const;

export const gameScenarios: Scenario[] = [
  {
    id: "one-text", track: "road", title: "One text on the way home",
    scene: "Traffic is moving and your phone lights up. Someone at home wants to know how far away you are.",
    options: [
      { text: "Read the message while you drive.", outcome: "Your eyes leave the road while traffic is moving." },
      { text: "Leave the phone alone until you’re safely parked.", outcome: "You can react to traffic and reply once the car is safely parked.", safe: true },
      { text: "Hold the phone low and type a quick reply.", outcome: "Typing divides your attention even when the phone is out of sight." },
    ],
    lesson: "Put your phone away before driving. A message can wait until you’re safely parked.",
    source: roadSource,
  },
  {
    id: "short-ride", track: "road", title: "Only five minutes away",
    scene: "You’re sharing a ride home. Someone in the back seat says they can skip the belt because the trip is so short.",
    options: [
      { text: "Wait for everyone to buckle up before moving.", outcome: "Everyone is secured before the car moves.", safe: true },
      { text: "Buckle up when you reach the main road.", outcome: "Everyone in the car is exposed to collision risk from the moment it moves." },
      { text: "Only ask the front passenger to buckle up.", outcome: "People in the back also need their seat belts." },
    ],
    lesson: "Buckle up on every trip and in every seat.",
    source: ["NHTSA seat belt guidance", "https://www.nhtsa.gov/risky-driving/seat-belts"],
  },
  {
    id: "rain-at-dusk", track: "road", title: "Rain just before dark",
    scene: "Rain reduces visibility and the road is getting slick. You’re approaching a bend at the posted speed limit.",
    options: [
      { text: "Keep the same speed because it’s within the limit.", outcome: "The posted limit doesn’t account for the visibility and grip you have right now." },
      { text: "Follow the car ahead more closely so you can see its lights.", outcome: "Closing the gap leaves less room to stop if the car ahead slows." },
      { text: "Reduce speed before the bend and leave extra room ahead.", outcome: "You give yourself more time and space to respond in the rain.", safe: true },
    ],
    lesson: "Choose your speed for the conditions and leave enough space to stop.",
    source: roadSource,
  },
  {
    id: "party", track: "road", title: "The ride after a party",
    scene: "Your friend drank alcohol and offers to drive everyone home. They say they feel fine.",
    options: [
      { text: "Ask them to drive slowly and take side streets.", outcome: "A different route doesn’t make an impaired driver safe." },
      { text: "Arrange a sober driver or another ride.", outcome: "You get home without relying on someone who has been drinking.", safe: true },
      { text: "Give them coffee and leave right away.", outcome: "Coffee doesn’t make it safe for someone who has been drinking to drive." },
    ],
    lesson: "Arrange a sober ride before drinking.",
    source: roadSource,
  },
  {
    id: "fire-alarm", track: "home", title: "Smoke alarm in the hallway",
    scene: "The smoke alarm sounds. You see smoke in one hallway and have a clear alternate exit outside.",
    options: [
      { text: "Collect your laptop and valuables first.", outcome: "Looking for belongings delays getting to the clear exit." },
      { text: "Leave through the clear exit, stay outside, and call for help.", outcome: "You get away from smoke and can tell responders what you saw.", safe: true },
      { text: "Go back in once you reach the meeting point.", outcome: "Re-entering can put you back in the path of smoke and fire." },
    ],
    lesson: "Use a clear way out and meet outside. Call for help from safety and let firefighters handle re-entry.",
    source: fireSource,
  },
  {
    id: "escape-plan", track: "home", title: "Everyone got out. Where are they?",
    scene: "You are making an escape plan with the people you live with. Your home has more than one way out.",
    options: [
      { text: "Agree on a specific outdoor meeting place and practise getting there.", outcome: "Everyone knows where to meet, even if they use different exits.", safe: true },
      { text: "Agree to meet in the hallway inside the building.", outcome: "The meeting point should be outside the building." },
      { text: "Plan to return through the main door to look for everyone.", outcome: "Re-entering a building during a fire can put you in danger." },
    ],
    lesson: "Pick an outdoor meeting point ahead of time and practise getting there.",
    source: fireSource,
  },
  {
    id: "flooded-route", track: "home", title: "Water across the road",
    scene: "After heavy rain, moving water covers the road ahead. You can turn around safely.",
    options: [
      { text: "Follow the larger vehicle that just went through.", outcome: "Another vehicle making it across doesn’t tell you how deep or fast the water is." },
      { text: "Walk into the water to check its depth.", outcome: "Moving water can sweep people off their feet." },
      { text: "Turn around and use an open route away from floodwater.", outcome: "You avoid a stretch where water may be deeper or faster than it looks.", safe: true },
    ],
    lesson: "Never enter floodwater on foot or in a vehicle. Follow local emergency instructions.",
    source: ["Ready.gov flood guidance", "https://www.ready.gov/floods"],
  },
  {
    id: "earthquake", track: "home", title: "A room starts shaking",
    scene: "You are indoors near a sturdy table when an earthquake begins. The table is within reach.",
    options: [
      { text: "Drop, cover under the sturdy table, and hold on.", outcome: "You protect your head and neck and stay with your cover during the shaking.", safe: true },
      { text: "Run past the windows to get outdoors immediately.", outcome: "Moving through the building during shaking can expose you to falling debris." },
      { text: "Stand beside the glass to see what’s happening.", outcome: "Glass can break during shaking." },
    ],
    lesson: "Indoors, drop, cover, and hold on until the shaking stops.",
    source: ["Ready.gov earthquake guidance", "https://www.ready.gov/earthquakes"],
  },
  {
    id: "emergency-call", track: "help", title: "Someone needs urgent help",
    scene: "You are in India. You are standing somewhere safe and someone nearby needs urgent emergency assistance.",
    options: [
      { text: "Post a video and wait for someone online to respond.", outcome: "An online post may never reach emergency services." },
      { text: "Call 112, explain what is happening and give a clear location.", outcome: "The operator can ask follow-up questions and identify where assistance is needed.", safe: true },
      { text: "Assume another witness has called.", outcome: "Emergency services may still be unaware of the situation." },
    ],
    lesson: "In India, call 112 for urgent police, fire, or medical assistance.",
    source: emergencySource,
  },
  {
    id: "find-entrance", track: "help", title: "The pin is behind a locked gate",
    scene: "You’ve requested help at a large campus. The map pin shows the building, but the nearest road entrance is locked.",
    options: [
      { text: "Give only the campus name and assume the crew knows the site.", outcome: "A campus name alone leaves responders to find the right building and entrance." },
      { text: "Move the incident pin to your home so it’s easier to describe.", outcome: "Responders could head to the wrong place." },
      { text: "Tell dispatch the building and floor, then name the open entrance.", outcome: "The crew has both the place they’re needed and a usable route in.", safe: true },
    ],
    lesson: "Give the actual incident location and a separate, usable entrance or landmark.",
    source: ["TERA reporting and tracking", "/track"],
  },
  {
    id: "check-in", track: "help", title: "Travelling alone after dark",
    scene: "Before a late journey home, you want someone to check on you if you don’t arrive when expected.",
    options: [
      { text: "Share your exact location publicly for anyone to see.", outcome: "A public post exposes your location to people you haven’t chosen." },
      { text: "Agree on a check-in time with a trusted person.", outcome: "Someone you choose knows when to check on you if they haven’t heard from you.", safe: true },
      { text: "Assume an installed app automatically tells someone where you are.", outcome: "A trusted contact needs to be set up and a check-in started before they can receive an alert." },
    ],
    lesson: "Choose who can see your information and agree on what they should do if you miss a check-in.",
    source: ["TERA Women’s Safety options", "/safety"],
  },
  {
    id: "danger", track: "help", title: "You need help right now",
    scene: "You feel unsafe in public in India, can make a call safely, and believe you’re in immediate danger.",
    options: [
      { text: "Call 112 and give your location to the operator.", outcome: "You reach the emergency response service directly.", safe: true },
      { text: "Start a check-in for later and wait for it to expire.", outcome: "A check-in is a scheduled contact alert, so waiting delays a request for urgent help." },
      { text: "Spend time filming first.", outcome: "Trying to collect evidence first delays your request for help." },
    ],
    lesson: "Reach safety and get help first.",
    source: emergencySource,
  },
];
