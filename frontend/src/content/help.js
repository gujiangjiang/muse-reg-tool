export const helpCategories = [
  { id: 'all', label: '全部指南' },
  { id: 'start', label: '快速开始' },
  { id: 'mail', label: '邮箱导入' },
  { id: 'proxy', label: '代理配置' },
  { id: 'tasks', label: '任务与结果' },
  { id: 'faq', label: '常见问题' },
]

export const helpGuides = [
  {
    id: 'quickstart', category: 'start', icon: 'Odometer', title: '第一次使用，从哪里开始？',
    description: '选好邮箱来源、准备代理，再从一条任务开始。',
    keywords: '入门 配置 顺序 新手',
    steps: [
      '使用自动收码时，先到「邮箱配置」选择 iCloud 中转 / OTP 链接池或 Hotmail / Outlook 接码池，点击「保存配置」。',
      '到「导入邮箱」按对应来源粘贴邮箱列表，导入后在「邮箱列表」确认可用数量。不同来源请分批导入。',
      '批量运行前，在「代理池」保存代理；若只做单次任务，在「单次注册」填写一条代理即可。',
      '需要兑换时先向「邀请码池」导入邀请码；暂时不兑换，可选择「仅注册激活（不兑码）」。',
      '先用「单次注册」检查收码和网络，确认结果后，再按需开启「全自动批量」。',
    ],
    notes: ['只想使用自己的邮箱？在「单次注册」选择「自定义邮箱」并手动输入验证码，可以直接开始，无需准备邮箱池。'],
    actions: [{ label: '邮箱配置', to: '/settings/mail' }, { label: '单次注册', to: '/register' }],
  },
  {
    id: 'icloud', category: 'mail', icon: 'Message', title: '如何批量导入 iCloud 邮箱？',
    description: '每行一个邮箱和取件链接，用四个短横线分隔。',
    keywords: 'icloud 隐藏我的邮件 中转 OTP 两段 txt 批量导入',
    steps: [
      '准备包含邮箱地址和取件链接的列表。取件链接需要能够返回该邮箱的邮件内容或受支持的 OTP JSON，仅有 iCloud 邮箱地址无法自动收码。',
      '打开「导入邮箱」，在「手动批量粘贴导入」的邮箱来源中选择「iCloud 中转 / OTP 链接池」。',
      '从文本文件复制内容到输入框，每行一条，使用 ---- 分隔邮箱与链接，再点击「批量导入」。',
      '在「邮箱列表」查看新增邮箱；到「邮箱配置」选中该来源并保存后，任务才会从对应池中领取邮箱。',
    ],
    sample: {
      label: 'iCloud 两段格式',
      text: 'alias-one@icloud.com----https://mail.example/otp/alias-one\nalias-two@icloud.com----https://mail.example/otp/alias-two',
      caption: '请把示例地址和链接替换成自己的有效数据。保留完整的链接参数和取件密钥。',
    },
    notes: [
      '已有本地 iCloud 工作台时，可使用导入页上方的「一键同步本地 iCloud 隐藏邮箱」。它需要兼容的工作台数据库及取信服务；数量上限 0 表示全部可领取邮箱。',
      '一键同步仅领取 unused 且尚未分配取件密钥的邮箱。提示没有新邮箱时，先检查工作台状态；已有密钥的邮箱可用对应取件链接手动导入。',
      '每批最多 5,000 个邮箱，文本不超过 2 MB。空行和以 # 开头的注释会忽略；任意一行格式不合法时，整批不会写入，请按报错行号修正。',
    ],
    actions: [{ label: '前往导入邮箱', to: '/import?kind=icloud_relay' }, { label: '查看邮箱列表', to: '/pool' }],
  },
  {
    id: 'outlook', category: 'mail', icon: 'Message', title: '如何批量导入 Hotmail / Outlook？',
    description: '选择 Hotmail / Outlook 接码池，按四段格式导入。',
    keywords: 'hotmail outlook 微软 四段 microsoft refresh_token client_id IMAP Graph',
    steps: [
      '准备每个邮箱对应的 email、password、client_id 和 refresh_token。Hotmail 与 Outlook 使用同一种导入方式。',
      '打开「导入邮箱」，将邮箱来源切换为「Hotmail / Outlook 接码池」。',
      '按下面的顺序粘贴，每行一个邮箱，四段之间均使用 ---- 分隔，点击「批量导入」。不要混入 iCloud 的两段内容。',
      '前往「邮箱配置」选择「Hotmail / Outlook 接码池」并保存，再到「单次注册」使用邮箱池模式检查收码。',
    ],
    sample: {
      label: 'Hotmail / Outlook 四段格式',
      text: 'example-one@hotmail.com----ExamplePassword----11111111-2222-3333-4444-555555555555----M.example_refresh_token_replace_with_your_own\nexample-two@outlook.com----ExamplePassword----11111111-2222-3333-4444-555555555555----M.another_refresh_token_replace_with_your_own',
      caption: '字段顺序：邮箱 ---- 密码 ---- client_id ---- refresh_token。示例令牌仅用于说明格式。',
    },
    notes: [
      'client_id 不能为空；refresh_token 至少 20 个字符，且需要与应用和邮箱匹配并具有读取邮件的权限。通过格式校验不代表令牌有效。',
      '当前批量导入需要保留四段结构，仅有「邮箱＋密码」两段不能按此来源导入。没有 OAuth 凭据时，可改用自定义邮箱并手动输入验证码。',
      '取信会尝试 Graph 和 IMAP。出现 invalid_grant、invalid_client 或认证失败时，先更新邮箱授权与凭据；IMAP 密码登录能否使用取决于邮箱策略。',
    ],
    actions: [{ label: '前往导入邮箱', to: '/import?kind=outlook' }, { label: '选择邮箱来源', to: '/settings/mail' }],
  },
  {
    id: 'proxy', category: 'proxy', icon: 'Connection', title: '如何导入并使用代理池？',
    description: '每行一条，支持 HTTP、SOCKS5 和四段认证格式。',
    keywords: '代理池 proxy proxies sticky socks5 socks5h http ip 覆盖 追加 导入',
    steps: [
      '打开「代理池」，把代理列表粘贴到左侧输入框，每行一条。可从 txt 文件复制，空行和以 # 开头的注释会忽略。',
      '第一次导入可点击「覆盖保存」；已有代理需要保留时，点击「追加合并」。相同文本会自动去重。',
      '在右侧查看格式检查结果；点击单条「测试」或「测试全部」，核对连通性和出口 IP。测试会实际通过代理访问外网，但不会发起注册。',
      '打开「全自动批量」，确认「代理池状态」显示已配置的数量，再设置并发和单 IP 上限。每个 Worker 会领取代理，并按上限轮换。',
    ],
    sample: {
      label: '支持的代理格式',
      text: '# 四段认证：主机:端口:用户名:密码\njp.proxy.example:8000:username:password\n# HTTP 认证代理\nhttp://username:password@203.0.113.10:8080\n# 无认证代理\n127.0.0.1:7890\n# SOCKS5 代理\nsocks5://username:password@203.0.113.20:1080',
      caption: '每种格式任选其一。SOCKS5 在请求时会规范为 socks5h，使用代理端解析 DNS。',
    },
    notes: [
      '「覆盖保存」会替换整个当前池；「追加合并」保留原有条目；「载入当前池」可把现有内容放回输入框编辑。',
      '代理池保存在当前浏览器的本地存储中。更换浏览器、访问地址或清除站点数据后，需要重新导入；建议自行保留一份代理列表。',
      '单次注册使用该页自己的单条代理输入，不自动从代理池挑选。批量任务的代理池为空时，会回退到单次注册中填写的代理。',
      '优先选择稳定且地区符合站点要求的节点。连通测试成功仅表示网络可达，账号是否通过地区检查以服务端结果为准。',
    ],
    actions: [{ label: '前往代理池', to: '/proxy' }, { label: '查看批量设置', to: '/auto' }],
  },
  {
    id: 'verification', category: 'tasks', icon: 'VideoPlay', title: '如何使用自己的邮箱和手动验证码？',
    description: '无需导入邮箱池，也可处理邮箱验证码和二次认证。',
    keywords: '验证码 自定义邮箱 手动 验证器 短信 TOTP 二次认证 2fa 超时',
    steps: [
      '在「单次注册」将邮箱来源切换为「自定义邮箱」，填写自己可以收信的地址，并检查代理和邀请码策略。',
      '点击「发送验证码并开始」，打开邮箱获取本次最新的 6 位验证码，在页面的验证区域提交。',
      '如需二次认证，选择页面提供的验证器、短信、恢复码或管理员码方式，再提交对应的认证码。',
      '验证通过后流程自动继续，任务结果会保存在「注册结果」。暂时不继续时，可点击「取消等待」。',
    ],
    notes: [
      '邮箱池也支持「手动输入」；自动收码超时或验证码无效时会提示人工输入。',
      '重发间隔为 60 秒，每个验证阶段最多重发 3 次；连续输错 3 次会结束任务。默认等待 300 秒，可在高级参数中调整为 60～900 秒。',
      '同一标签页刷新或切换页面后，可回到「单次注册」继续等待中的任务；服务重启后需要重新开始。验证码不会写入数据库、日志或浏览器存储。',
    ],
    actions: [{ label: '前往单次注册', to: '/register' }],
  },
  {
    id: 'invites', category: 'tasks', icon: 'Ticket', title: '邀请码与批量任务怎么配置？',
    description: '了解兑换策略、并发设置和自动暂停后的处理。',
    keywords: '邀请码 批量 并发 Worker 余量 兑换 暂停 恢复 waitlist',
    steps: [
      '在「邀请码池」每行粘贴一个邀请码并导入，按实际情况设置可用次数；服务端返回的额度和兑换结果优先。',
      '单次任务可从池中兑换、指定一个邀请码，或选择不兑换。批量任务可选择从池中兑换或仅注册激活。',
      '在「全自动批量」确认邮箱来源、代理池、并发数量、目标成功数和冷却时间。目标成功数 0 表示不设数量上限。',
      '若任务因地区候补、服务端拒绝等原因自动暂停，先查看日志并处理邮箱或代理问题，再决定是否恢复。',
    ],
    notes: ['启用「自有邀请码自动入池」后，成功获取的新邀请码会加入本地池。可用次数仍以服务端实际返回为准。'],
    actions: [{ label: '管理邀请码池', to: '/invites' }, { label: '批量任务', to: '/auto' }],
  },
  {
    id: 'results', category: 'tasks', icon: 'CircleCheck', title: '在哪里查看任务结果和导出账号？',
    description: '邮箱状态、任务日志和注册凭据分别查看。',
    keywords: '结果 导出 下载 日志 记录 凭据 数据库 备份',
    steps: [
      '「邮箱列表」用于查看待使用、进行中、已完成和失败的邮箱；更换凭据后可重新导入。',
      '「运行记录」用于查看每次任务的状态和日志，定位失败发生的阶段。',
      '「注册结果」保存已获取的账号信息，可按状态筛选、检测、补兑，并按页面提供的格式复制或导出。',
      '备份时停止服务，保存本项目的 var/ 运行目录；若仍使用旧版数据位置或环境变量指定路径，请同时备份实际数据。',
    ],
    notes: ['重复导入会更新变更的邮箱凭据，并保留正在使用和已经完成的邮箱状态。导出文件可能含账号凭据和取件密钥，请自行妥善保存。'],
    actions: [{ label: '查看注册结果', to: '/registered' }, { label: '查看运行记录', to: '/runs' }],
  },
  {
    id: 'troubleshooting', category: 'faq', icon: 'QuestionFilled', title: '导入失败、收不到码或启动报错？',
    description: '常见问题的检查顺序与处理方法。',
    keywords: '错误 失败 500 Internal Server Error 无邮箱 端口 找不到 4173',
    questions: [
      { title: '导入提示第几行格式不合法', answer: '检查来源是否选对、---- 分隔符是否完整、字段顺序和段数是否正确。iCloud 为两段，Hotmail / Outlook 为四段；任意一行错误会拒绝整批，修正后重新导入即可。' },
      { title: '已经导入，却提示没有可用邮箱', answer: '到「邮箱配置」确认当前启用的来源，并在「邮箱列表」检查该来源是否还有可用条目。导入页选择来源只决定本批数据如何解析，不会自动切换任务使用的来源。' },
      { title: '没有收到验证码，或总是提示无效', answer: '先确认邮箱能收信，检查垃圾邮件和取件链接，使用本次任务最新邮件中的验证码。Hotmail / Outlook 检查令牌与读取邮件权限。单次任务可改为手动输入，并按页面冷却时间重发。' },
      { title: '本地 iCloud 一键同步报错', answer: '确认已配置兼容的本地工作台，数据库路径正确，且 4173 取信服务正常。没有工作台时，可以直接手动导入每个邮箱的取件链接；不需要使用本地同步按钮。' },
      { title: '代理测试成功，注册仍进入候补', answer: '连通测试只检查网络和出口 IP，不代表地区或账号符合站点要求。查看任务日志中的服务端返回，不要反复恢复同一个被拒绝的批量任务。' },
      { title: '启动后显示 Internal Server Error', answer: '先检查启动窗口是否提示 8766 端口被占用。移动或删除旧项目不会停止后台进程；停止旧服务后从当前项目重新启动，或使用 --port 9000 换一个端口。' },
      { title: '更换浏览器后代理池不见了', answer: '代理池保存在浏览器本地。不同浏览器、不同访问地址与端口之间不会共享，请重新导入自己的代理列表。邮箱和注册结果保存在服务端数据库中。' },
    ],
    actions: [{ label: '查看运行记录', to: '/runs' }],
  },
]

export function filterHelpGuides(query = '', category = 'all') {
  const terms = String(query).trim().toLowerCase().split(/\s+/).filter(Boolean)
  return helpGuides.filter(guide => {
    if (category !== 'all' && guide.category !== category) return false
    const content = JSON.stringify(guide).toLowerCase()
    return terms.every(term => content.includes(term))
  })
}
