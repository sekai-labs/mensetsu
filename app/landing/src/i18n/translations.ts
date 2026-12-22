export type LandingLocale = 'en' | 'ja' | 'fr';

export const LANDING_LOCALES: Array<{ code: LandingLocale; label: string; name: string; path: string }> = [
  { code: 'en', label: 'EN', name: 'English', path: '/' },
  { code: 'ja', label: '日本語', name: '日本語', path: '/ja/' },
  { code: 'fr', label: 'FR', name: 'Français', path: '/fr/' },
];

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
    eyebrow: string;
    slides: Array<{ titleLead: string; titleAccent: string }>;
    lede: string;
    cta: string;
    docsCta: string;
    frameTag: string;
    frameMeta: string;
    frameAlt: string;
  };
  pipeline: {
    eyebrow: string;
    title: string;
    lede: string;
    cards: [
      {
        tag: string;
        title: string;
        description: string;
        image: string;
        alt: string;
      },
      {
        tag: string;
        title: string;
        description: string;
        image: string;
        alt: string;
      },
    ];
    guideLink: string;
  };
  faq: {
    eyebrow: string;
    title: string;
    lede: string;
    items: Array<{ question: string; answer: string }>;
  };
  cta: {
    eyebrow: string;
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
      questions: 'Questions',
      docs: 'Docs',
      signIn: 'Sign in',
      openWorkspace: 'Open workspace',
      openShort: 'Open',
      githubLabel: 'Mensetsu on GitHub',
      codebergLabel: 'Mensetsu on Codeberg',
    },
    hero: {
      eyebrow: '01 / EVIDENCE',
      slides: [
        { titleLead: 'Prepare with', titleAccent: 'verified proof.' },
        { titleLead: 'Prepare with', titleAccent: 'cited sources.' },
        { titleLead: 'Prepare with', titleAccent: 'ordered study.' },
      ],
      lede: 'Put your résumé, the job description, and cited company engineering notes in one workspace. See what your past work proves, what is missing, and what to study first.',
      cta: 'Open workspace',
      docsCta: 'Read the docs',
      frameTag: '01 / CV & JD MATCH',
      frameMeta: 'Role fit · Evidence audit',
      frameAlt: 'Mensetsu workspace comparing CV evidence against job description requirements with Role Fit 82%',
    },
    pipeline: {
      eyebrow: '02–03 / WORKSPACE ARTIFACTS',
      title: 'Every claim cited. Every gap ordered.',
      lede: 'After matching your résumé against the role, Mensetsu gathers inspectable company sources and maps missing topics into a prerequisite study graph.',
      cards: [
        {
          tag: '02 / CITED RESEARCH',
          title: 'Sources with URLs and quoted excerpts',
          description: 'Engineering blog posts, architecture notes, and incident write-ups are stored with direct URLs, timestamps, and exact snippets.',
          image: '/images/crop-sources.png',
          alt: 'Mensetsu workspace listing cited company research sources with URLs and quoted excerpts',
        },
        {
          tag: '03 / KNOWLEDGE GRAPH',
          title: 'Concepts ordered by prerequisites',
          description: 'Missing requirements are connected to foundational topics so you study dependencies in order before tackling system design drills.',
          image: '/images/crop-graph.png',
          alt: 'Mensetsu workspace displaying the skill relationships knowledge graph',
        },
      ],
      guideLink: 'Read the preparation guide ->',
    },
    faq: {
      eyebrow: '04 / QUESTIONS',
      title: 'Common questions',
      lede: 'Straight answers about how Mensetsu handles sources, workspaces, and self-hosting.',
      items: [
        {
          question: 'How does Mensetsu avoid made-up company claims?',
          answer: 'Every company finding is stored with its source URL, page title, quoted snippet, and retrieval timestamp. If a claim has no inspectable source behind it, it does not enter the brief.',
        },
        {
          question: 'What do I need to start a workspace?',
          answer: 'Your résumé, the target company and role name, and the job description. You can also add public engineering blog or docs URLs you want checked.',
        },
        {
          question: 'Can I self-host it with my own model keys?',
          answer: 'Yes. Mensetsu is open source and runs locally or on your own server via Docker Compose with your own LLM and search provider keys.',
        },
        {
          question: 'Are my résumé and notes kept separate per application?',
          answer: 'Yes. Each target role gets its own isolated workspace for CV comparison, company sources, study plan, and practice notes.',
        },
        {
          question: 'How is this different from asking a general AI chat?',
          answer: 'General chats mix roles together, lose track of prerequisites, and rarely keep verifiable citations. Mensetsu keeps every finding linked to its source and orders what you study around your actual gaps.',
        },
      ],
    },
    cta: {
      eyebrow: '05 / WORKSPACE',
      title: 'Start with one role',
      lede: 'Open a workspace for your next interview, or read the documentation first.',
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
      questions: 'よくある質問',
      docs: 'ドキュメント',
      signIn: 'サインイン',
      openWorkspace: 'ワークスペースを開く',
      openShort: '開く',
      githubLabel: 'GitHubでMensetsuを見る',
      codebergLabel: 'CodebergでMensetsuを見る',
    },
    hero: {
      eyebrow: '01 / EVIDENCE',
      slides: [
        { titleLead: '確かな根拠で、', titleAccent: '実力を示す。' },
        { titleLead: '一次出典で、', titleAccent: '企業を知る。' },
        { titleLead: '前提順序で、', titleAccent: '不足を埋める。' },
      ],
      lede: '職務経歴書、求人票、出典付きの企業技術情報をひとつのワークスペースにまとめます。強みと不足点を整理し、学ぶ順番を明確にします。',
      cta: 'ワークスペースを開く',
      docsCta: 'ドキュメントを読む',
      frameTag: '01 / CV & JD MATCH',
      frameMeta: '適合度 · 根拠監査',
      frameAlt: '職務経歴書と求人要件の比較を表示するMensetsuワークスペース',
    },
    pipeline: {
      eyebrow: '02–03 / WORKSPACE ARTIFACTS',
      title: 'すべての情報に出典を。すべての不足に順序を。',
      lede: '経歴書と求人要件の比較に続き、検証可能な企業ソースと前提知識の依存関係グラフを整理します。',
      cards: [
        {
          tag: '02 / CITED RESEARCH',
          title: 'URLと抜粋付きの企業リサーチ',
          description: '技術ブログや障害振り返り記事などを、元のURL・取得日時・抜粋テキストとセットで記録します。',
          image: '/images/crop-sources.png',
          alt: '出典付きの企業リサーチ一覧を表示するMensetsuワークスペース',
        },
        {
          tag: '03 / KNOWLEDGE GRAPH',
          title: '前提知識の順序で学ぶグラフ',
          description: '不足している技術要件を基礎トピックと結びつけ、システム設計演習の前に学ぶ順番を示します。',
          image: '/images/crop-graph.png',
          alt: 'スキル関係と前提順序を示すナレッジグラフ',
        },
      ],
      guideLink: '準備ガイドを読む ->',
    },
    faq: {
      eyebrow: '04 / QUESTIONS',
      title: 'よくある質問',
      lede: '出典の扱い、ワークスペースの分離、セルフホストについての回答です。',
      items: [
        {
          question: '根拠のない企業情報が混ざるのをどう防いでいますか？',
          answer: 'すべての企業情報に出典URL・ページタイトル・抜粋・取得日時を紐づけて保存します。確認できる一次情報がない主張は出力に含めません。',
        },
        {
          question: 'ワークスペースを始めるのに何が必要ですか？',
          answer: '職務経歴書、応募先の企業名・職種名、求人票の3点です。確認したい公開技術ブログやドキュメントのURLも追加できます。',
        },
        {
          question: '自分のモデルAPIキーでセルフホストできますか？',
          answer: 'はい。Mensetsuはオープンソースで、Docker Composeを使って手元や自社サーバー上で自身のLLM・検索キーを用いて動かせます。',
        },
        {
          question: '経歴書やメモは応募案件ごとに分かれていますか？',
          answer: 'はい。応募するポジションごとに独立したワークスペースが作られ、比較結果や出典、学習メモが混ざることはありません。',
        },
        {
          question: '一般的なAIチャットに相談するのと何が違いますか？',
          answer: '通常のチャットは文脈や前提順序が散らかり、出典の検証も曖昧になりがちです。Mensetsuは全情報に一次リンクを残し、不足項目を前提順に整理します。',
        },
      ],
    },
    cta: {
      eyebrow: '05 / WORKSPACE',
      title: 'まずは1つの応募から',
      lede: '面接予定のポジション用ワークスペースを開くか、先にドキュメントをご覧ください。',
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
      questions: 'Questions',
      docs: 'Docs',
      signIn: 'Connexion',
      openWorkspace: 'Ouvrir l’espace',
      openShort: 'Ouvrir',
      githubLabel: 'Mensetsu sur GitHub',
      codebergLabel: 'Mensetsu sur Codeberg',
    },
    hero: {
      eyebrow: '01 / EVIDENCE',
      slides: [
        { titleLead: 'Préparez avec', titleAccent: 'des preuves vérifiées.' },
        { titleLead: 'Préparez avec', titleAccent: 'des sources citées.' },
        { titleLead: 'Préparez avec', titleAccent: 'un plan ordonné.' },
      ],
      lede: 'Rassemblez votre CV, l’offre d’emploi et les notes techniques citées de l’entreprise dans un seul espace. Voyez ce qui correspond, ce qui manque et par où commencer.',
      cta: 'Ouvrir l’espace',
      docsCta: 'Lire la doc',
      frameTag: '01 / CV & JD MATCH',
      frameMeta: 'Adéquation · Audit des preuves',
      frameAlt: 'Espace Mensetsu comparant le CV aux exigences du poste',
    },
    pipeline: {
      eyebrow: '02–03 / WORKSPACE ARTIFACTS',
      title: 'Chaque fait sourcé. Chaque lacune ordonnée.',
      lede: 'Après l’analyse de votre CV, Mensetsu rassemble des sources vérifiables et relie les notions manquantes dans un graphe de prérequis.',
      cards: [
        {
          tag: '02 / CITED RESEARCH',
          title: 'Sources avec URL et extraits cités',
          description: 'Articles d’ingénierie, notes d’architecture et retours d’incidents conservés avec URL directe, horodatage et extrait exact.',
          image: '/images/crop-sources.png',
          alt: 'Espace Mensetsu listant les sources techniques citées',
        },
        {
          tag: '03 / KNOWLEDGE GRAPH',
          title: 'Notions ordonnées par prérequis',
          description: 'Les compétences manquantes sont reliées aux bases nécessaires afin de réviser dans le bon ordre.',
          image: '/images/crop-graph.png',
          alt: 'Espace Mensetsu affichant le graphe des relations de compétences',
        },
      ],
      guideLink: 'Lire le guide de préparation ->',
    },
    faq: {
      eyebrow: '04 / QUESTIONS',
      title: 'Questions fréquentes',
      lede: 'Réponses directes sur les sources, l’isolation des espaces et l’auto-hébergement.',
      items: [
        {
          question: 'Comment Mensetsu évite-t-il les informations inventées sur l’entreprise ?',
          answer: 'Chaque découverte est enregistrée avec son URL source, son titre, l’extrait cité et la date de collecte. Sans source vérifiable, l’affirmation n’est pas retenue.',
        },
        {
          question: 'Que faut-il pour démarrer un espace ?',
          answer: 'Votre CV, le nom de l’entreprise et du poste, ainsi que la fiche de poste. Vous pouvez aussi ajouter des liens publics vers le blog ou la doc technique.',
        },
        {
          question: 'Puis-je l’auto-héberger avec mes propres clés de modèle ?',
          answer: 'Oui. Mensetsu est open source et se déploie en local ou sur votre serveur via Docker Compose avec vos propres clés LLM et de recherche.',
        },
        {
          question: 'Mon CV et mes notes sont-ils séparés par candidature ?',
          answer: 'Oui. Chaque poste visé dispose de son propre espace isolé pour la comparaison, les sources, le plan d’étude et les notes.',
        },
        {
          question: 'En quoi est-ce différent d’un chat IA généraliste ?',
          answer: 'Un chat généraliste mélange les contextes, perd les prérequis et cite rarement ses sources. Mensetsu garde chaque preuve liée à son URL et ordonne vos révisions selon vos écarts réels.',
        },
      ],
    },
    cta: {
      eyebrow: '05 / WORKSPACE',
      title: 'Commencez par un poste',
      lede: 'Ouvrez un espace pour votre prochain entretien, ou lisez d’abord la documentation.',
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
