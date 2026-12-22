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
    whatYouCanDo: string;
    docs: string;
    signIn: string;
    openWorkspace: string;
    openShort: string;
    githubLabel: string;
    codebergLabel: string;
  };
  hero: {
    titleLead: string;
    titleAccent: string;
    slides: Array<{ titleLead: string; titleAccent: string }>;
    lede: string;
    previewCompany: string;
    previewRole: string;
    previewScore: string;
    previewRows: Array<{ title: string; detail: string; badge: string; tone: 'match' | 'gap' }>;
    previewFoot: string;
    previewLink: string;
    previewAlts: [string, string, string];
    pocketLeftTitle: string;
    pocketLeftText: string;
    tagline: string;
    cta: string;
    pocketRightTitle: string;
    pocketRightText: string;
  };
  pipeline: {
    title: string;
    lede: string;
    steps: Array<{ num: string; title: string; description: string }>;
    guidePrompt: string;
    guideLink: string;
  };
  features: {
    title: string;
    lede: string;
    items: Array<{ tag: string; title: string; description: string }>;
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
      title: 'Mensetsu | Interview preparation, with evidence you can inspect',
      description: 'Prepare for a technical interview by comparing your experience with a target role, reviewing sourced company research, and planning what to study.',
    },
    nav: {
      howItWorks: 'How it works',
      whatYouCanDo: 'What you can do',
      docs: 'Docs',
      signIn: 'Sign in',
      openWorkspace: 'Open workspace',
      openShort: 'Open',
      githubLabel: 'Mensetsu on GitHub',
      codebergLabel: 'Mensetsu on Codeberg',
    },
    hero: {
      titleLead: 'Walk in',
      titleAccent: 'ready.',
      slides: [
        { titleLead: 'Walk in', titleAccent: 'ready.' },
        { titleLead: 'Know the', titleAccent: 'company.' },
        { titleLead: 'Close the', titleAccent: 'gaps.' },
      ],
      lede: 'Put your résumé, the job post, and cited company research in one place. See where your experience fits, what’s missing, and what to review first.',
      previewCompany: 'Northwind Systems',
      previewRole: 'Senior Platform Engineer',
      previewScore: '82% Role Fit',
      previewRows: [
        {
          title: 'Kubernetes control planes',
          detail: '“Owned reconciliation path for 40+ clusters.”',
          badge: 'Evidence found',
          tone: 'match',
        },
        {
          title: 'Multi-region failover',
          detail: 'Practice fencing & write-conflict runbook.',
          badge: 'Study gap',
          tone: 'gap',
        },
      ],
      previewFoot: '3 cited engineering sources · Illustrative sample',
      previewLink: 'See how it works →',
      previewAlts: [
        'Mensetsu workspace showing CV and job description comparison',
        'Mensetsu workspace showing cited company research sources',
        'Mensetsu workspace showing the prerequisite knowledge graph',
      ],
      pocketLeftTitle: 'Evidence you can check',
      pocketLeftText: 'Every company finding keeps its source URL, snippet, and confidence.',
      tagline: 'Prepare the role before the room.',
      cta: 'Open workspace',
      pocketRightTitle: 'Role-focused study',
      pocketRightText: 'Practice from the actual job requirements and your own experience.',
    },
    pipeline: {
      title: 'How one preparation comes together',
      lede: 'Start with your résumé and the job post, then work through company research, missing skills, and practice questions in order.',
      steps: [
        { num: '01', title: 'Add the role', description: 'Enter the company and role, then attach your résumé, the job description, and any public engineering links.' },
        { num: '02', title: 'Check the sources', description: 'Read engineering notes alongside the original article links and quoted passages.' },
        { num: '03', title: 'Spot the gaps', description: 'See which requirements your résumé already covers, where you’re thin, and how to tighten your examples.' },
        { num: '04', title: 'Follow the study plan', description: 'Work through topics in prerequisite order and practice questions tailored to that role.' },
      ],
      guidePrompt: 'Want the full walkthrough?',
      guideLink: 'Read the preparation guide →',
    },
    features: {
      title: 'What you get in each workspace',
      lede: 'Everything stays tied to the role you’re applying for, with the original source links intact.',
      items: [
        { tag: 'Source-cited', title: 'Company research you can check', description: 'Every finding about a company links back to the original page, so you can verify it before bringing it up.' },
        { tag: 'CV vs. JD', title: 'Side-by-side comparison', description: 'Match your past work directly against the job requirements and see which areas need stronger examples.' },
        { tag: 'Study order', title: 'A plan built from your gaps', description: 'Missing topics turn into an ordered study path, a concept graph, and practice questions with answer outlines.' },
        { tag: 'Per role', title: 'Separate space for each application', description: 'Keep each company, research notes, and practice scratchpad separate so you can pick up where you left off.' },
      ],
    },
    cta: {
      title: 'Start with one role',
      lede: 'Open a workspace for the interview you’re preparing for, or read the docs first.',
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
      description: '職務経歴書と求人要件を比較し、出典付きの企業リサーチと学習計画を一つのワークスペースで整理します。',
    },
    nav: {
      howItWorks: '仕組み',
      whatYouCanDo: '機能',
      docs: 'ドキュメント',
      signIn: 'サインイン',
      openWorkspace: 'ワークスペースを開く',
      openShort: '開く',
      githubLabel: 'GitHubでMensetsuを見る',
      codebergLabel: 'CodebergでMensetsuを見る',
    },
    hero: {
      titleLead: '確かな根拠で、',
      titleAccent: '面接へ。',
      slides: [
        { titleLead: '確かな根拠で、', titleAccent: '面接へ。' },
        { titleLead: '出典を揃えて、', titleAccent: '面接へ。' },
        { titleLead: '準備を整えて、', titleAccent: '面接へ。' },
      ],
      lede: '職務経歴書と求人票、出典付きの企業情報をひとつの場所にまとめます。どこが合っていて何が足りないかを見ながら、学ぶ順番を決められます。',
      previewCompany: 'Northwind Systems',
      previewRole: 'シニア プラットフォーム エンジニア',
      previewScore: '82% 適合度',
      previewRows: [
        {
          title: 'Kubernetes コントロールプレーン',
          detail: '「40以上のクラスタで調整パスを主導」',
          badge: '根拠あり',
          tone: 'match',
        },
        {
          title: 'マルチリージョン フェイルオーバー',
          detail: 'フェンシングと書き込み競合のランブックを復習',
          badge: '学習ギャップ',
          tone: 'gap',
        },
      ],
      previewFoot: '引用元エンジニアリング記事 3件 · サンプル表示',
      previewLink: '仕組みを見る →',
      previewAlts: [
        '職務経歴書と求人票の比較を表示するMensetsuワークスペース',
        '出典付きの企業リサーチ一覧を表示するMensetsuワークスペース',
        '前提順序付きのナレッジグラフを表示するMensetsuワークスペース',
      ],
      pocketLeftTitle: '検証できる出典情報',
      pocketLeftText: 'すべての企業リサーチに引用URL・抜粋・信頼度を保持します。',
      tagline: '本番の前に、役割を整理する。',
      cta: 'ワークスペースを開く',
      pocketRightTitle: '職務要件に直結した学習',
      pocketRightText: '実際の求人要件とあなた自身の経験に基づいて演習します。',
    },
    pipeline: {
      title: 'ひとつの面接準備を、順を追って進める',
      lede: '経歴書と求人票を起点に、企業リサーチ、不足項目の確認、演習まで順番に進められます。',
      steps: [
        { num: '01', title: 'ターゲットを設定', description: '企業名と職種を指定し、職務経歴書・求人票・公開技術リンクを登録します。' },
        { num: '02', title: '出典付きリサーチを確認', description: 'アーキテクチャや技術的知見を、引用元URLと抜粋と並べて確認できます。' },
        { num: '03', title: '経験とギャップを比較', description: '経歴書で証明済みの要件と不足観点を把握し、表現の改善点を見つけます。' },
        { num: '04', title: '学習と実践演習', description: '前提順序付きの学習プランに沿って、職種特化の想定質問を演習します。' },
      ],
      guidePrompt: '詳しい手順を確認しますか？',
      guideLink: '準備ガイドを読む →',
    },
    features: {
      title: 'ワークスペースでできること',
      lede: '応募するポジションごとに、一次情報のリンクを残したまま整理できます。',
      items: [
        { tag: '出典明記', title: '検証できるリサーチ', description: 'すべての技術情報に出典リンクと文脈を保持。面接で話す前に一次情報を確認できます。' },
        { tag: '根拠ベース', title: 'ポジション別の比較分析', description: '経歴書の強みと不足要件を並べて表示し、求人票に即した改善案を提示します。' },
        { tag: '段階的学習', title: '実行できる学習計画', description: 'ギャップを前提順序付きの学習項目、ナレッジグラフ、想定質問集に変換します。' },
        { tag: '案件別管理', title: '応募ごとに独立した空間', description: '企業・職種・調査メモをワークスペース単位で分離し、いつでも途中から再開できます。' },
      ],
    },
    cta: {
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
      description: 'Comparez votre CV à un poste cible, consultez des recherches sourcées sur l’entreprise et suivez un plan d’étude structuré.',
    },
    nav: {
      howItWorks: 'Fonctionnement',
      whatYouCanDo: 'Capacités',
      docs: 'Docs',
      signIn: 'Connexion',
      openWorkspace: 'Ouvrir l’espace',
      openShort: 'Ouvrir',
      githubLabel: 'Mensetsu sur GitHub',
      codebergLabel: 'Mensetsu sur Codeberg',
    },
    hero: {
      titleLead: 'Arrivez',
      titleAccent: 'prêt.',
      slides: [
        { titleLead: 'Arrivez', titleAccent: 'prêt.' },
        { titleLead: 'Connaissez', titleAccent: 'l’équipe.' },
        { titleLead: 'Comblez', titleAccent: 'les écarts.' },
      ],
      lede: 'Rassemblez votre CV, l’offre d’emploi et les articles techniques de l’entreprise au même endroit. Voyez ce qui correspond, ce qui manque et par quoi commencer.',
      previewCompany: 'Northwind Systems',
      previewRole: 'Senior Platform Engineer',
      previewScore: '82 % d’adéquation',
      previewRows: [
        {
          title: 'Plans de contrôle Kubernetes',
          detail: '« Responsable du chemin de réconciliation sur 40+ clusters. »',
          badge: 'Preuve trouvée',
          tone: 'match',
        },
        {
          title: 'Basculement multi-région',
          detail: 'Réviser le runbook de fencing et conflits d’écriture.',
          badge: 'Écart à travailler',
          tone: 'gap',
        },
      ],
      previewFoot: '3 sources techniques citées · Exemple illustratif',
      previewLink: 'Voir le fonctionnement →',
      previewAlts: [
        'Espace Mensetsu affichant la comparaison entre le CV et l’offre d’emploi',
        'Espace Mensetsu affichant les sources et citations de recherche sur l’entreprise',
        'Espace Mensetsu affichant le graphe de connaissances par prérequis',
      ],
      pocketLeftTitle: 'Des preuves vérifiables',
      pocketLeftText: 'Chaque information conserve son URL source, son extrait et sa confiance.',
      tagline: 'Préparez le poste avant l’entretien.',
      cta: 'Ouvrir l’espace',
      pocketRightTitle: 'Étude ciblée sur le poste',
      pocketRightText: 'Entraînez-vous à partir des exigences réelles et de votre parcours.',
    },
    pipeline: {
      title: 'Comment se déroule une préparation',
      lede: 'Partez de votre CV et de l’offre, puis avancez dans l’ordre entre sources techniques, écarts et exercices.',
      steps: [
        { num: '01', title: 'Définir la cible', description: 'Indiquez l’entreprise et le poste, puis joignez votre CV, la fiche de poste et vos liens techniques.' },
        { num: '02', title: 'Inspecter les sources', description: 'Consultez les notes d’architecture et découvertes d’ingénierie avec leurs URLs d’origine.' },
        { num: '03', title: 'Comparer expérience et écarts', description: 'Identifiez les exigences prouvées par votre CV, les manques et les formulations à affiner.' },
        { num: '04', title: 'Étudier et répéter', description: 'Suivez un plan ordonné par prérequis et entraînez-vous sur des questions ciblées.' },
      ],
      guidePrompt: 'Envie du guide détaillé ?',
      guideLink: 'Lire le guide de préparation →',
    },
    features: {
      title: 'Ce que vous trouvez dans chaque espace',
      lede: 'Tout reste lié au poste visé, avec les liens vers les sources d’origine.',
      items: [
        { tag: 'Sourcé', title: 'Des recherches vérifiables', description: 'Consultez chaque information technique avec son lien source et son extrait avant de la citer en entretien.' },
        { tag: 'Factuel', title: 'Une comparaison ciblée', description: 'Visualisez côte à côte vos points forts extraits du CV et les exigences manquantes du poste.' },
        { tag: 'Ordonné', title: 'Un plan d’étude concret', description: 'Transformez les écarts en modules ordonnés, graphe de connaissances et questions d’entraînement.' },
        { tag: 'Isolé', title: 'Un espace par opportunité', description: 'Gardez chaque entreprise, poste, dossier de recherche et brouillon séparés pour reprendre à tout moment.' },
      ],
    },
    cta: {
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
