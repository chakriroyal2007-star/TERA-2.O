type Clip = {
  title: string;
  description: string;
  file: string;
};

type Scenario = {
  id: string;
  title: string;
  source: string;
  takeaway: string;
  clips: Clip[];
};

export const awarenessScenarios: Scenario[] = [
  {
    id: "following-distance",
    title: "Rear-end collisions",
    source: "b-roll?item=1798",
    takeaway: "Leave enough space to stop if traffic ahead slows suddenly. Look beyond the vehicle immediately ahead and begin slowing early.",
    clips: [
      {
        title: "What changes when the vehicle brakes in time",
        description: "Watch controlled front crash prevention tests with a soft vehicle target. Compare contact with the target and runs where braking prevents it.",
        file: "MS1811780/62462_dc_mc21075_aeb_examples_IIHS.mp4",
      },
    ],
  },
  {
    id: "loss-of-control",
    title: "Loss of control",
    source: "b-roll?item=1555",
    takeaway: "Slow before a bend, especially when grip is reduced. Use smooth steering and braking, and give yourself more room in the rain.",
    clips: [
      {
        title: "What a loss of grip looks like",
        description: "This electronic stability control demonstration shows how quickly a vehicle can depart from its intended path and how stability control helps.",
        file: "MS1811855/62462_dc_mc21021_esc_ue_IIHS.mp4",
      },
    ],
  },
  {
    id: "night-crossings",
    title: "Pedestrian crossings at night",
    source: "b-roll?cat=91",
    takeaway: "Slow before crossings and look for people at both edges of the road. Be ready to stop even when the crossing appears clear.",
    clips: [
      {
        title: "How hard it can be to see people at night",
        description: "Watch how pedestrians come into view as vehicles approach after dark.",
        file: "MS1810888/62462_dc_mc22061_06_nighttime_aeb_peds_at_night_ns_IIHS.mp4",
      },
      {
        title: "How nighttime braking is tested",
        description: "See how engineers prepare a pedestrian dummy for a controlled nighttime braking test.",
        file: "MS1810889/62462_dc_mc22061_02_nighttime_aeb_preparing_for_test_ns_IIHS.mp4",
      },
    ],
  },
  {
    id: "red-lights",
    title: "Running a red light",
    source: "b-roll?cat=81",
    takeaway: "Watch the signal as you approach. Stop before the line on red and enter the intersection only when you have a clear path.",
    clips: [
      {
        title: "What happens when traffic enters against the light",
        description: "A controlled crash recreation shows a side impact at an intersection.",
        file: "MS1811536/CS16009_REDLIGHT_broll_stringout_SLATE.mp4",
      },
      {
        title: "Read the signals before you reach the junction",
        description: "See real intersections, traffic signals, and the signs drivers encounter on approach.",
        file: "MS1811848/62462_dc_dv13006_red_light_b_roll_camera_signs_IIHS.mp4",
      },
    ],
  },
  {
    id: "rear-seat-belts",
    title: "Rear-seat seat belts",
    source: "b-roll?cat=92",
    takeaway: "Buckle up in every seat before the vehicle moves. Keep the lap belt low across the hips and the shoulder belt across the chest.",
    clips: [
      {
        title: "What happens to an unbelted rear passenger",
        description: "Watch the crash-test dummy move forward from the rear seat during a controlled impact.",
        file: "MS1811770/62462_dc_04_Rear_Pass_Tests.mp4",
      },
    ],
  },
  {
    id: "child-passengers",
    title: "Child passengers",
    source: "b-roll?cat=76",
    takeaway: "Choose a restraint that fits the child and vehicle. Follow both the restraint instructions and the vehicle manual when installing it.",
    clips: [
      {
        title: "Why child restraints matter",
        description: "A controlled demonstration shows why how a child is restrained changes what happens in a crash.",
        file: "MS1811845/62462_dc_mc17070_importance_demo_ue_IIHS.mp4",
      },
      {
        title: "Installing a child restraint",
        description: "Watch parents install restraints using a vehicle’s lower anchors and tethers.",
        file: "MS1811782/62462_dc_mc19045_latch_installation_ue_IIHS.mp4",
      },
    ],
  },
  {
    id: "helmets",
    title: "Motorcycle helmets",
    source: "b-roll?cat=80",
    takeaway: "Wear a properly fitted helmet that meets the applicable safety standard and fasten the strap before riding. Passengers need one too.",
    clips: [
      {
        title: "Riding with an exposed head",
        description: "Real road footage shows riders travelling without helmets.",
        file: "MS1810763/MC23077_No_Helmets.mp4",
      },
    ],
  },
  {
    id: "trucks",
    title: "Following and passing trucks",
    source: "b-roll?cat=83",
    takeaway: "Keep a generous gap behind trucks, avoid lingering alongside them, and leave plenty of room before moving back into their lane.",
    clips: [
      {
        title: "When a truck cannot stop in time",
        description: "A controlled test shows a truck approaching a vehicle target without automatic emergency braking.",
        file: "MS1810892/62462_dc_mc20078_aeb_wo_aeb_IIHS.mp4",
      },
      {
        title: "Sharing the road with large trucks",
        description: "Watch trucks in real traffic and look for the space drivers need when following and passing.",
        file: "MS1811842/62462_dc_mc20078_trucks_on_the_road_ns_IIHS.mp4",
      },
    ],
  },
];
