export type LandingLocale = 'en' | 'ja' | 'fr';

export const LANDING_LOCALES: Array<{ code: LandingLocale; label: string; name: string; path: string }> = [
  { code: 'en', label: 'EN', name: 'English', path: '/' },
  { code: 'ja', label: '日本語', name: '日本語', path: '/ja/' },
  { code: 'fr', label: 'FR', name: 'Français', path: '/fr/' },
];

export type StepIconKind = 'proof' | 'graph' | 'rehearse';
export type FaqIconKind = 'source' | 'resume' | 'docker' | 'room' | 'spark';

export interface LandingCopy {
  meta: { title: string; description: string };
  nav: {
    howItWorks: string;
    questions: string;
    docs: string;
    signIn: string;
    openWorkspace: string;
    openShort: string;
    githubLabel: string;
    codebergLabel: string;
  };
  hero: {
    ariaTitle: string;
    leftNoteTitle: string;
    leftNoteText: string;
    rightNoteTitle: string;
    rightNoteText: string;
    bottomRightTitle: string;
    bottomRightText: string;
    slides: Array<{
      topWord: string;
      bottomWord: string;
      captionTitle: string;
      captionText: string;
      kind: 'sources' | 'match' | 'graph';
    }>;
    cta: string;
  };
  pipeline: {
    showcaseTitle: string;
    showcaseLede: string;
    showcaseItems: Array<{
      title: string;
      caption: string;
      image: string;
      alt: string;
      width: number;
      height: number;
    }>;
    stepsTitle: string;
    stepsLede: string;
    steps: Array<{
      icon: StepIconKind;
      tone: 'mint' | 'butter' | 'peach';
      title: string;
      description: string;
    }>;
    guideLink: string;
  };
  faq: {
    title: string;
    lede: string;
    items: Array<{
      icon: FaqIconKind;
      question: string;
      answer: string;
    }>;
  };
  cta: {
    title: string;
    lede: string;
    primary: string;
    secondary: string;
  };
  footer: {
    summary: string;
    docsTitle: string;
    workspaceTitle: string;
    openSourceTitle: string;
    docsOverview: string;
    docsPrepare: string;
    docsSetup: string;
    docsSecurity: string;
    bottomLeft: string;
    bottomRight: string;
  };
}

export const landingTranslations: Record<LandingLocale, LandingCopy> = {
  en: {
    meta: {
      title: 'Mensetsu | Evidence-backed technical interview preparation',
      description: 'Compare your résumé against a target role, verify cited company research, and study missing concepts in prerequisite order.',
    },
    nav: {
      howItWorks: 'How it works',
      questions: 'Q&A',
      docs: 'Docs',
      signIn: 'Sign in',
      openWorkspace: 'Open workspace',
      openShort: 'Open',
      githubLabel: 'Mensetsu on GitHub',
      codebergLabel: 'Mensetsu on Codeberg',
    },
    hero: {
      ariaTitle: 'Mensetsu: Cited company research, CV-to-role gap matching, and ordered study paths.',
      leftNoteTitle: '100% Source-Backed',
      leftNoteText: 'Every company note keeps its URL and excerpt.',
      rightNoteTitle: 'Role-Isolated',
      rightNoteText: 'Résumé, gaps, and study graph per target job.',
      bottomRightTitle: 'Self-host ready',
      bottomRightText: 'Run locally via Docker with your own model keys.',
      slides: [
        {
          topWord: 'SOURCES',
          bottomWord: 'CITED.',
          captionTitle: 'Provenance first',
          captionText: 'Every company finding keeps its URL, title, and quoted excerpt.',
          kind: 'sources',
        },
        {
          topWord: 'CV & ROLE',
          bottomWord: 'MATCHED.',
          captionTitle: 'Line-by-line audit',
          captionText: 'See what your résumé proves and which requirements are missing.',
          kind: 'match',
        },
        {
          topWord: 'STUDY',
          bottomWord: 'ORDERED.',
          captionTitle: 'Prerequisite graph',
          captionText: 'Learn missing foundations first, then drill role-scoped questions.',
          kind: 'graph',
        },
      ],
      cta: 'Open workspace',
    },
    pipeline: {
      showcaseTitle: 'Inside a prepared workspace.',
      showcaseLede: 'Scroll to spread the actual screens — CV fit audit, cited company sources, and prerequisite skill graph.',
      showcaseItems: [
        {
          title: 'CV & JD Match',
          caption: 'Evidence-tagged fit score with explicit gaps.',
          image: '/images/crop-match.png',
          alt: 'Mensetsu workspace comparing CV evidence against job description requirements',
          width: 1788,
          height: 1328,
        },
        {
          title: 'Cited Research',
          caption: 'Engineering posts stored with URLs and snippets.',
          image: '/images/crop-sources.png',
          alt: 'Mensetsu workspace listing cited company research sources with URLs',
          width: 1756,
          height: 858,
        },
        {
          title: 'Knowledge Graph',
          caption: 'Missing topics ordered by prerequisites.',
          image: '/images/crop-graph.png',
          alt: 'Mensetsu workspace displaying the skill relationships knowledge graph',
          width: 1756,
          height: 1214,
        },
      ],
      stepsTitle: 'Three steps to the door.',
      stepsLede: 'From raw résumé and job post to a calm, verifiable study plan.',
      steps: [
        {
          icon: 'proof',
          tone: 'mint',
          title: 'See the proof',
          description: 'Each job requirement is matched to a line from your résumé, or clearly marked missing.',
        },
        {
          icon: 'graph',
          tone: 'butter',
          title: 'Climb in order',
          description: 'Missing skills become a prerequisite graph so you cover basics before system design.',
        },
        {
          icon: 'rehearse',
          tone: 'peach',
          title: 'Rehearse',
          description: 'Practice from a role-scoped question book with answer outlines, pitfalls, and follow-ups.',
        },
      ],
      guideLink: 'Read the preparation guide',
    },
    faq: {
      title: 'Quick Q&A',
      lede: 'Straight answers on citations, isolated role rooms, and self-hosting.',
      items: [
        {
          icon: 'source',
          question: 'How does Mensetsu avoid made-up company claims?',
          answer: 'Every company finding is stored with its source URL, page title, quoted snippet, and retrieval timestamp. If a claim has no inspectable source behind it, it does not enter the brief.',
        },
        {
          icon: 'resume',
          question: 'What do I need to start a workspace?',
          answer: 'Your résumé, the target company and role name, and the job description. You can also add public engineering blog or docs URLs you want checked.',
        },
        {
          icon: 'docker',
          question: 'Can I self-host it with my own model keys?',
          answer: 'Yes. Mensetsu is open source and runs locally or on your own server via Docker Compose with your own LLM and search provider keys.',
        },
        {
          icon: 'room',
          question: 'Are my résumé and notes kept separate per application?',
          answer: 'Yes. Each target role gets its own isolated workspace for CV comparison, company sources, study plan, and practice notes.',
        },
        {
          icon: 'spark',
          question: 'How is this different from asking a general AI chat?',
          answer: 'General chats mix roles together, lose track of prerequisites, and rarely keep verifiable citations. Mensetsu keeps every finding linked to its source and orders what you study around your actual gaps.',
        },
      ],
    },
    cta: {
      title: 'Your next role gets its own room.',
      lede: 'Company research keeps its sources. Self-host with Docker if you prefer.',
      primary: 'Open workspace',
      secondary: 'Read the docs',
    },
    footer: {
      summary: 'Technical interview prep backed by your résumé, the job post, and cited company sources.',
      docsTitle: 'Documentation',
      workspaceTitle: 'Workspace',
      openSourceTitle: 'Open Source',
      docsOverview: 'Overview',
      docsPrepare: 'Prepare an interview',
      docsSetup: 'Install and configure',
      docsSecurity: 'Security & architecture',
      bottomLeft: 'Mensetsu (面接) · Interview preparation workspace',
      bottomRight: 'Verify important company claims against their cited sources.',
    },
  },
  ja: {
    meta: {
      title: 'Mensetsu | 根拠を検証できる技術面接対策ワークスペース',
      description: '職務経歴書と求人要件を比較し、出典付きの企業リサーチと前提順序付きの学習計画を一つのワークスペースで整理します。',
    },
    nav: {
      howItWorks: '仕組み',
      questions: 'Q&A',
      docs: 'ドキュメント',
      signIn: 'サインイン',
      openWorkspace: 'ワークスペースを開く',
      openShort: '開く',
      githubLabel: 'GitHubでMensetsuを見る',
      codebergLabel: 'CodebergでMensetsuを見る',
    },
    hero: {
      ariaTitle: 'Mensetsu：出典付き企業リサーチ、経歴書と求人のギャップ分析、前提順序付きの学習計画。',
      leftNoteTitle: '一次出典を保持',
      leftNoteText: 'すべての企業調査にURLと抜粋を記録。',
      rightNoteTitle: '応募ごとに分離',
      rightNoteText: '経歴書・不足・学習グラフを専用室で管理。',
      bottomRightTitle: 'セルフホスト対応',
      bottomRightText: 'Dockerと自身のAPIキーで手元でも動作。',
      slides: [
        {
          topWord: 'SOURCES',
          bottomWord: 'CITED.',
          captionTitle: '一次出典を保持',
          captionText: 'すべての企業調査にURL・タイトル・抜粋テキストを記録します。',
          kind: 'sources',
        },
        {
          topWord: 'CV & ROLE',
          bottomWord: 'MATCHED.',
          captionTitle: '要件ごとの根拠照合',
          captionText: '職務経歴書で証明できる点と不足している要件を一目で把握。',
          kind: 'match',
        },
        {
          topWord: 'STUDY',
          bottomWord: 'ORDERED.',
          captionTitle: '前提順序グラフ',
          captionText: '基礎から順に学び、応募職種向けの想定質問で仕上げます。',
          kind: 'graph',
        },
      ],
      cta: 'ワークスペースを開く',
    },
    pipeline: {
      showcaseTitle: '実際のワークスペース画面。',
      showcaseLede: 'スクロールすると、適合度分析・出典付きリサーチ・前提知識グラフの画面が広がります。',
      showcaseItems: [
        {
          title: '経歴書と求人の比較',
          caption: '根拠付きの適合スコアと不足要件の明示。',
          image: '/images/crop-match.png',
          alt: '職務経歴書と求人要件の比較を表示するMensetsuワークスペース',
          width: 1788,
          height: 1328,
        },
        {
          title: '出典付きリサーチ',
          caption: 'URLと抜粋付きで保存される技術情報。',
          image: '/images/crop-sources.png',
          alt: '出典付きの企業リサーチ一覧を表示するMensetsuワークスペース',
          width: 1756,
          height: 858,
        },
        {
          title: 'ナレッジグラフ',
          caption: '前提知識の依存順で整理された学習マップ。',
          image: '/images/crop-graph.png',
          alt: 'スキル関係と前提順序を示すナレッジグラフ',
          width: 1756,
          height: 1214,
        },
      ],
      stepsTitle: '面接までの3ステップ。',
      stepsLede: '経歴書と求人票から、検証可能で落ち着いた学習計画へ。',
      steps: [
        {
          icon: 'proof',
          tone: 'mint',
          title: '根拠を確かめる',
          description: '各求人要件を職務経歴書の記述と照合し、不足している箇所を明確にします。',
        },
        {
          icon: 'graph',
          tone: 'butter',
          title: '前提順に学ぶ',
          description: '不足スキルを依存関係グラフで整理し、基礎から順番に穴を埋めます。',
        },
        {
          icon: 'rehearse',
          tone: 'peach',
          title: '実践に備える',
          description: '応募職種に絞った想定質問集で、回答構成・落とし穴・深掘りを確認します。',
        },
      ],
      guideLink: '準備ガイドを読む',
    },
    faq: {
      title: 'よくある質問 (Q&A)',
      lede: '出典の扱い、ワークスペース分離、セルフホストについての回答です。',
      items: [
        {
          icon: 'source',
          question: '根拠のない企業情報が混ざるのをどう防いでいますか？',
          answer: 'すべての企業情報に出典URL・ページタイトル・抜粋・取得日時を紐づけて保存します。確認できる一次情報がない主張は出力に含めません。',
        },
        {
          icon: 'resume',
          question: 'ワークスペースを始めるのに何が必要ですか？',
          answer: '職務経歴書、応募先の企業名・職種名、求人票の3点です。確認したい公開技術ブログやドキュメントのURLも追加できます。',
        },
        {
          icon: 'docker',
          question: '自分のモデルAPIキーでセルフホストできますか？',
          answer: 'はい。Mensetsuはオープンソースで、Docker Composeを使って手元や自社サーバー上で自身のLLM・検索キーを用いて動かせます。',
        },
        {
          icon: 'room',
          question: '経歴書やメモは応募案件ごとに分かれていますか？',
          answer: 'はい。応募するポジションごとに独立したワークスペースが作られ、比較結果や出典、学習メモが混ざることはありません。',
        },
        {
          icon: 'spark',
          question: '一般的なAIチャットに相談するのと何が違いますか？',
          answer: '通常のチャットは文脈や前提順序が散らかり、出典の検証も曖昧になりがちです。Mensetsuは全情報に一次リンクを残し、不足項目を前提順に整理します。',
        },
      ],
    },
    cta: {
      title: '次の応募ポジションに、専用の準備室を。',
      lede: '企業リサーチは出典付きで保持。Dockerでのセルフホストにも対応しています。',
      primary: 'ワークスペースを開く',
      secondary: 'ドキュメントを読む',
    },
    footer: {
      summary: '出典付き企業リサーチ、適合度比較、構造化された学習計画を備えた技術面接対策ワークスペース。',
      docsTitle: 'ドキュメント',
      workspaceTitle: 'ワークスペース',
      openSourceTitle: 'オープンソース',
      docsOverview: '概要',
      docsPrepare: '面接準備を始める',
      docsSetup: 'インストールと設定',
      docsSecurity: 'セキュリティと設計',
      bottomLeft: 'Mensetsu (面接) · 技術面接対策ワークスペース',
      bottomRight: '重要な企業情報は必ず引用元の一次情報でご確認ください。',
    },
  },
  fr: {
    meta: {
      title: 'Mensetsu | Préparation aux entretiens techniques appuyée par des preuves',
      description: 'Comparez votre CV à un poste cible, vérifiez des recherches sourcées sur l’entreprise et étudiez dans l’ordre des prérequis.',
    },
    nav: {
      howItWorks: 'Fonctionnement',
      questions: 'Q&R',
      docs: 'Docs',
      signIn: 'Connexion',
      openWorkspace: 'Ouvrir l’espace',
      openShort: 'Ouvrir',
      githubLabel: 'Mensetsu sur GitHub',
      codebergLabel: 'Mensetsu sur Codeberg',
    },
    hero: {
      ariaTitle: 'Mensetsu : recherches sourcées, adéquation CV/poste et parcours d’étude ordonné.',
      leftNoteTitle: '100% Sourcé',
      leftNoteText: 'Chaque fait garde son URL et son extrait.',
      rightNoteTitle: 'Isolé par poste',
      rightNoteText: 'CV, écarts et graphe dédiés à chaque offre.',
      bottomRightTitle: 'Auto-hébergeable',
      bottomRightText: 'Déployez via Docker avec vos propres clés.',
      slides: [
        {
          topWord: 'SOURCES',
          bottomWord: 'CITÉES.',
          captionTitle: 'Traçabilité d’abord',
          captionText: 'Chaque fait sur l’entreprise garde son URL, son titre et un extrait exact.',
          kind: 'sources',
        },
        {
          topWord: 'CV & POSTE',
          bottomWord: 'ALIGNÉS.',
          captionTitle: 'Audit ligne par ligne',
          captionText: 'Voyez ce que votre CV prouve et quelles exigences restent à combler.',
          kind: 'match',
        },
        {
          topWord: 'ÉTUDE',
          bottomWord: 'ORDONNÉE.',
          captionTitle: 'Graphe de prérequis',
          captionText: 'Revoyez les bases nécessaires avant les questions ciblées du poste.',
          kind: 'graph',
        },
      ],
      cta: 'Ouvrir l’espace',
    },
    pipeline: {
      showcaseTitle: 'Dans un espace préparé.',
      showcaseLede: 'Faites défiler pour déployer les écrans réels — analyse CV, sources citées et graphe des prérequis.',
      showcaseItems: [
        {
          title: 'Adéquation CV & Poste',
          caption: 'Score appuyé sur des preuves et écarts explicites.',
          image: '/images/crop-match.png',
          alt: 'Espace Mensetsu comparant le CV aux exigences du poste',
          width: 1788,
          height: 1328,
        },
        {
          title: 'Recherches citées',
          caption: 'Articles techniques conservés avec URL et extraits.',
          image: '/images/crop-sources.png',
          alt: 'Espace Mensetsu listant les sources techniques citées',
          width: 1756,
          height: 858,
        },
        {
          title: 'Graphe de connaissances',
          caption: 'Notions manquantes ordonnées par prérequis.',
          image: '/images/crop-graph.png',
          alt: 'Espace Mensetsu affichant le graphe des relations de compétences',
          width: 1756,
          height: 1214,
        },
      ],
      stepsTitle: 'Trois étapes jusqu’à l’entretien.',
      stepsLede: 'Du CV brut et de l’offre vers un plan d’étude clair et vérifiable.',
      steps: [
        {
          icon: 'proof',
          tone: 'mint',
          title: 'Voir les preuves',
          description: 'Chaque exigence est reliée à une ligne de votre CV, ou marquée comme manquante.',
        },
        {
          icon: 'graph',
          tone: 'butter',
          title: 'Suivre l’ordre',
          description: 'Les notions manquantes deviennent un graphe de prérequis pour réviser les bases d’abord.',
        },
        {
          icon: 'rehearse',
          tone: 'peach',
          title: 'S’entraîner',
          description: 'Un carnet de questions ciblées avec plans de réponse, pièges et relances.',
        },
      ],
      guideLink: 'Lire le guide de préparation',
    },
    faq: {
      title: 'Questions fréquentes',
      lede: 'Réponses directes sur les sources, l’isolation des espaces et l’auto-hébergement.',
      items: [
        {
          icon: 'source',
          question: 'Comment Mensetsu évite-t-il les informations inventées sur l’entreprise ?',
          answer: 'Chaque découverte est enregistrée avec son URL source, son titre, l’extrait cité et la date de collecte. Sans source vérifiable, l’affirmation n’est pas retenue.',
        },
        {
          icon: 'resume',
          question: 'Que faut-il pour démarrer un espace ?',
          answer: 'Votre CV, le nom de l’entreprise et du poste, ainsi que la fiche de poste. Vous pouvez aussi ajouter des liens publics vers le blog ou la doc technique.',
        },
        {
          icon: 'docker',
          question: 'Puis-je l’auto-héberger avec mes propres clés de modèle ?',
          answer: 'Oui. Mensetsu est open source et se déploie en local ou sur votre serveur via Docker Compose avec vos propres clés LLM et de recherche.',
        },
        {
          icon: 'room',
          question: 'Mon CV et mes notes sont-ils séparés par candidature ?',
          answer: 'Oui. Chaque poste visé dispose de son propre espace isolé pour la comparaison, les sources, le plan d’étude et les notes.',
        },
        {
          icon: 'spark',
          question: 'En quoi est-ce différent d’un chat IA généraliste ?',
          answer: 'Un chat généraliste mélange les contextes, perd les prérequis et cite rarement ses sources. Mensetsu garde chaque preuve liée à son URL et ordonne vos révisions selon vos écarts réels.',
        },
      ],
    },
    cta: {
      title: 'Chaque poste a son propre espace.',
      lede: 'Les recherches gardent leurs sources. Auto-hébergez via Docker si vous préférez.',
      primary: 'Ouvrir l’espace',
      secondary: 'Lire la doc',
    },
    footer: {
      summary: 'Préparation aux entretiens techniques appuyée par des preuves — recherche sourcée, analyse d’adéquation et plan d’étude.',
      docsTitle: 'Documentation',
      workspaceTitle: 'Espace',
      openSourceTitle: 'Open Source',
      docsOverview: 'Vue d’ensemble',
      docsPrepare: 'Préparer un entretien',
      docsSetup: 'Installation & configuration',
      docsSecurity: 'Sécurité & architecture',
      bottomLeft: 'Mensetsu (面接) · Espace de préparation aux entretiens',
      bottomRight: 'Vérifiez les informations clés via leurs sources citées.',
    },
  },
};
