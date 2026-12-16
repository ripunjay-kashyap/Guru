import type { Bilingual, TeacherClass } from './types'

export const BANNER_THEMES = [
  'bg-gradient-to-br from-[#1D1D1F] via-[#2A2D38] to-[#3B4256]',
  'bg-gradient-to-br from-[#1B365D] via-[#244A7A] to-[#2F629B]',
  'bg-gradient-to-br from-[#1B4332] via-[#245943] to-[#2F7054]',
]

export const initials = (name: string) =>
  name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('') || 'G'

export interface SampleAssignment {
  id: string
  title: Bilingual
  details: Bilingual
  due: Bilingual
  kind: 'due' | 'assigned'
  topic: Bilingual
}

export interface SampleClassroom {
  id: string
  name: Bilingual
  teacher: string
  code: string
  banner: string
  subject: Bilingual
  about: Bilingual
  assignments: SampleAssignment[]
}

export const SAMPLE_CLASSROOMS: SampleClassroom[] = [
  {
    id: 'sample-math',
    name: { en: 'Class 10-B: Mathematics', hi: 'कक्षा 10-B: गणित' },
    teacher: 'Meera Iyer',
    code: 'MTH10B',
    banner: BANNER_THEMES[0] ?? '',
    subject: { en: 'Mathematics · Class 10', hi: 'गणित · कक्षा 10' },
    about: {
      en: 'Algebra, quadratic equations, matrices, and trigonometry practice with step-by-step verification.',
      hi: 'बीजगणित, द्विघात समीकरण, आव्यूह और त्रिकोणमिति का चरण-दर-चरण अभ्यास।',
    },
    assignments: [
      {
        id: 'a-math-1',
        title: { en: 'Quadratic Roots Set 4', hi: 'द्विघात मूल सेट 4' },
        details: {
          en: 'Solve 5 quadratic equations by factorization and formula method. Show every intermediate step clearly in your working.',
          hi: 'गुणनखंड और सूत्र विधि से 5 द्विघात समीकरण हल करें। अपने हल में हर मध्यवर्ती चरण साफ़ लिखें।',
        },
        due: { en: 'Due today, 6:00 PM', hi: 'आज शाम 6:00 बजे तक' },
        kind: 'due',
        topic: { en: 'Quadratics', hi: 'द्विघात' },
      },
      {
        id: 'a-math-2',
        title: { en: 'Matrix Determinants Practice', hi: 'आव्यूह सारणिक अभ्यास' },
        details: {
          en: 'Compute determinants for 2x2 and 3x3 matrices and verify inverse steps.',
          hi: '2x2 और 3x3 आव्यूह के सारणिक निकालें और व्युत्क्रम चरण जाँचें।',
        },
        due: { en: 'Due Friday', hi: 'शुक्रवार तक' },
        kind: 'assigned',
        topic: { en: 'Matrices', hi: 'आव्यूह' },
      },
    ],
  },
  {
    id: 'sample-physics',
    name: { en: 'Class 10-B: Physics', hi: 'कक्षा 10-B: भौतिकी' },
    teacher: 'Arjun Verma',
    code: 'PHY10B',
    banner: BANNER_THEMES[1] ?? '',
    subject: { en: 'Physics · Class 10', hi: 'भौतिकी · कक्षा 10' },
    about: {
      en: 'Kinematics, laws of motion, and unit-checked numerical problem solving.',
      hi: 'गतिकी, गति के नियम और इकाई-जाँच आधारित संख्यात्मक प्रश्न।',
    },
    assignments: [
      {
        id: 'a-phy-1',
        title: { en: 'Kinematics Motion Graphs', hi: 'गतिकी गति ग्राफ़' },
        details: {
          en: 'Convert speeds to SI units (m/s) before substituting into v² = u² + 2as. Upload a photo of your derivation.',
          hi: 'v² = u² + 2as में मान रखने से पहले चाल को SI इकाई (m/s) में बदलें। अपने हल की फ़ोटो अपलोड करें।',
        },
        due: { en: 'Due tomorrow', hi: 'कल तक' },
        kind: 'assigned',
        topic: { en: 'Kinematics', hi: 'गतिकी' },
      },
    ],
  },
  {
    id: 'sample-chem',
    name: { en: 'Class 10-B: Chemistry', hi: 'कक्षा 10-B: रसायन' },
    teacher: 'Priya Nair',
    code: 'CHM10B',
    banner: BANNER_THEMES[2] ?? '',
    subject: { en: 'Chemistry · Class 10', hi: 'रसायन विज्ञान · कक्षा 10' },
    about: {
      en: 'Stoichiometry, mole concept, and chemical equation balancing.',
      hi: 'रससमीकरणमिति, मोल अवधारणा और रासायनिक समीकरण संतुलन।',
    },
    assignments: [],
  },
]

export const SAMPLE_TEACHER_CLASSES: TeacherClass[] = [
  {
    id: 'sample-c1',
    name: 'Class 10-B: Mathematics',
    join_code: 'MTH10B',
    students: 34,
    mistakes_this_week: 14,
    top_misconception: { en: 'Sign flip across =', hi: 'बराबर के पार चिह्न गलती' },
  },
  {
    id: 'sample-c2',
    name: 'Class 10-B: Physics',
    join_code: 'PHY10B',
    students: 31,
    mistakes_this_week: 11,
    top_misconception: { en: 'Unit conversion (km/h to m/s)', hi: 'इकाई रूपांतरण (km/h से m/s)' },
  },
  {
    id: 'sample-c3',
    name: 'Class 10-B: Chemistry',
    join_code: 'CHM10B',
    students: 29,
    mistakes_this_week: 3,
    top_misconception: { en: 'Stoichiometric ratio', hi: 'रससमीकरण अनुपात' },
  },
]
