using System;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace MOD_GGBH01
{
    /// <summary>
    /// 使用游戏自带的 UGUI（挂在 g.ui 的 UI 层）创建修改器窗口。
    /// v7：不再依赖 uGUI InputField / EventSystem 射线来接收输入，
    /// 文本框与按钮都由本组件用 UnityEngine.Input 手动命中与编辑，
    /// 同时用全屏透明 Image 挡掉游戏自身的 uGUI 点击。
    /// </summary>
    public class CheatWindow : MonoBehaviour
    {
        public CheatWindow(IntPtr ptr) : base(ptr) { }

        private const int PageSize = 12;
        private const float PanelW = 640f;
        private const float PanelH = 580f;

        private bool visible = false; // 默认隐藏，Insert 呼出（构建后 SetVisible(visible,true) 会按此应用）
        private bool built;
        private int tab;
        private int page;
        private int itemPage;
        private string selectedAttr = "";
        private string status = "";
        private string lastError = "";
        private bool clickLogged;

        private Font font;
        private bool fontTried;

        private GameObject panelGo;
        private RectTransform panelRt;
        private GameObject blockerGo;
        private GameObject attrPageGo;
        private GameObject itemPageGo;
        private Text statusText;
        private Text attrSelectedLabel;
        private Text attrPageText;
        private Text itemPageText;
        private Text itemCountLabel;

        private class UiField
        {
            public string Name;
            public Image Bg;
            public Text Text;
            public Text Placeholder;
            public RectTransform Rect;
            public string Value = "";
            public string PlaceholderText = "";
        }

        private UiField attrSearchInput;
        private UiField attrEditInput;
        private UiField itemSearchInput;
        private UiField itemIdInput;
        private UiField itemCountInput;
        private readonly List<UiField> fields = new List<UiField>();
        private UiField activeField;

        private class AttrEntry
        {
            public string Name;
            public string Label;
            public PropertyInfo Prop;
            public FieldInfo Field;
        }

        private class ItemEntry
        {
            public int Id;
            public string Name;
        }

        private class Hit
        {
            public int Action;
            public RectTransform Rect;
            public Image Bg;
            public Text Label;
            public Color Normal;
            public Color Hover;
        }

        private class RowVisual
        {
            public Hit Hit;
            public Text NameText;
        }

        private static List<AttrEntry> attrCache;
        private List<AttrEntry> filteredAttr;
        private string lastAttrQuery = null;
        private static List<ItemEntry> itemCache;
        private List<ItemEntry> filteredItem;
        private string lastItemQuery = null;

        private readonly List<Hit> hits = new List<Hit>();
        private readonly Hit[] attrRowHits = new Hit[PageSize];
        private readonly RowVisual[] itemRows = new RowVisual[PageSize];
        private Hit tabAttrHit;
        private Hit tabItemHit;

        private static readonly Color ColBg = new Color(0.08f, 0.09f, 0.12f, 0.94f);
        private static readonly Color ColBtn = new Color(0.17f, 0.21f, 0.31f, 1f);
        private static readonly Color ColBtnHover = new Color(0.27f, 0.33f, 0.47f, 1f);
        private static readonly Color ColBtnActive = new Color(0.24f, 0.42f, 0.62f, 1f);
        private static readonly Color ColRow = new Color(0.13f, 0.16f, 0.23f, 1f);
        private static readonly Color ColRowHover = new Color(0.22f, 0.28f, 0.40f, 1f);
        private static readonly Color ColInput = new Color(0.05f, 0.06f, 0.09f, 1f);
        private static readonly Color ColInputFocus = new Color(0.10f, 0.15f, 0.24f, 1f);
        private static readonly Color ColText = new Color(0.94f, 0.94f, 0.94f, 1f);
        private static readonly Color ColDim = new Color(0.62f, 0.66f, 0.74f, 1f);
        private static readonly Color ColGold = new Color(1f, 0.88f, 0.42f, 1f);

        private void Update()
        {
            try
            {
                if (Input.GetKeyDown(KeyCode.Insert))
                {
                    SetVisible(!visible);
                }
                if (!built)
                {
                    TryBuild();
                }
                if (!built) return;
                InputGate.BlockGame = visible;
                GameInputSuppressor.Set(visible);
                if (!visible) return;

                Vector2 mouse = Input.mousePosition;
                Hit hovered = FindHit(mouse);
                UpdateHover(hovered);

                if (Input.GetMouseButtonDown(0))
                {
                    UiField f = FindField(mouse);
                    if (f != null)
                    {
                        SetFocus(f);
                        LogClickDiagnostics(mouse);
                    }
                    else if (hovered != null)
                    {
                        HandleAction(hovered.Action);
                        LogClickDiagnostics(mouse);
                    }
                    else if (!IsInsidePanel(mouse))
                    {
                        SetFocus(null);
                    }
                }

                if (activeField != null)
                {
                    HandleKeyboard();
                }
                Refresh();
            }
            catch (Exception ex)
            {
                if (lastError != ex.Message)
                {
                    lastError = ex.Message;
                    Debug.LogError("[GGBH01] UI update error: " + ex);
                }
            }
        }

        private void OnDestroy()
        {
            InputGate.BlockGame = false;
            GameInputSuppressor.Set(false);
            if (blockerGo != null)
            {
                try { UnityEngine.Object.Destroy(blockerGo); } catch { }
                blockerGo = null;
            }
        }

        private void SetVisible(bool v, bool force = false)
        {
            bool changed = (v != visible);
            if (!changed && !force) return;
            visible = v;
            if (panelGo != null) panelGo.SetActive(v);
            if (blockerGo != null) blockerGo.SetActive(v);
            InputGate.BlockGame = v;
            GameInputSuppressor.Set(v);
            if (!v)
            {
                SetFocus(null);
                ClearSelection();
            }
            if (changed || force)
            {
                Debug.Log("[GGBH01] panel " + (v ? "visible" : "hidden"));
            }
        }

        private static void ClearSelection()
        {
            try
            {
                if (EventSystem.current != null) EventSystem.current.SetSelectedGameObject(null);
            }
            catch { }
        }

        private void LoadFont()
        {
            if (fontTried) return;
            fontTried = true;
            try
            {
                string[] paths = new string[] { "texture/font/heiti", "texture/font/hanwen", "texture/font/cuti", "texture/font/cutiHanwen" };
                for (int i = 0; i < paths.Length && font == null; i++)
                {
                    try { font = g.res.Load<Font>(paths[i]); } catch (Exception ex) { Debug.Log("[GGBH01] font load " + paths[i] + " err: " + ex.Message); }
                }
                Debug.Log("[GGBH01] font = " + (font == null ? "null" : font.name));
            }
            catch (Exception ex)
            {
                Debug.LogError("[GGBH01] LoadFont error: " + ex);
            }
        }

        private void TryBuild()
        {
            if (built) return;
            try
            {
                if (g.ui == null) return;
                GameObject layerGo = null;
                try { layerGo = g.ui.GetLayer(UILayer.Window); } catch (Exception ex) { lastError = ex.Message; Debug.LogError("[GGBH01] GetLayer error: " + ex); return; }
                if (layerGo == null) return;

                LoadFont();

                panelRt = MakeRect(layerGo.transform, "GGBH_Trainer", 20f, 20f, PanelW, PanelH);
                panelGo = panelRt.gameObject;
                Image bg = panelGo.AddComponent<Image>();
                bg.color = ColBg;
                bg.raycastTarget = true;

                AddText(panelRt, "Title", "鬼谷通用修改器 v7（Insert 显示/隐藏，中文名请用粘贴）", 12f, 4f, 616f, 28f, 22f, TextAnchor.MiddleLeft, ColText);

                tabAttrHit = AddButton(panelRt, "属性修改", 12f, 36f, 150f, 28f, 1, 20f, ColRow);
                tabItemHit = AddButton(panelRt, "物品获取", 170f, 36f, 150f, 28f, 2, 20f, ColRow);

                attrPageGo = MakeRect(panelRt, "AttrPage", 0f, 0f, PanelW, PanelH).gameObject;
                itemPageGo = MakeRect(panelRt, "ItemPage", 0f, 0f, PanelW, PanelH).gameObject;
                itemPageGo.SetActive(false);
                BuildAttrPage();
                BuildItemPage();

                statusText = AddText(panelRt, "Status", "", 12f, 542f, 616f, 26f, 17f, TextAnchor.MiddleLeft, ColDim);

                BuildBlocker();

                built = true;
                SetVisible(visible, true);

                bool canvas = false;
                bool raycaster = false;
                try { canvas = layerGo.GetComponentInParent<Canvas>() != null; } catch { }
                try { raycaster = layerGo.GetComponentInParent<GraphicRaycaster>() != null; } catch { }
                Debug.Log("[GGBH01] UGUI panel built layer=" + layerGo.name + " canvas=" + canvas + " raycaster=" + raycaster + " eventSystem=" + (EventSystem.current != null) + " blocker=" + (blockerGo != null));
            }
            catch (Exception ex)
            {
                if (lastError != ex.ToString())
                {
                    lastError = ex.ToString();
                    Debug.LogError("[GGBH01] BuildUI error: " + ex);
                }
            }
        }

        private void BuildBlocker()
        {
            try
            {
                GameObject layer = null;
                try { layer = g.ui.GetLayer(UILayer.FullEffect); } catch { }
                if (layer == null) { try { layer = g.ui.GetLayer(UILayer.Window); } catch { } }
                if (layer == null) return;

                RectTransform rt = MakeRect(layer.transform, "GGBH_Blocker", 0f, 0f, 0f, 0f);
                rt.anchorMin = Vector2.zero;
                rt.anchorMax = Vector2.one;
                rt.pivot = new Vector2(0.5f, 0.5f);
                rt.anchoredPosition = Vector2.zero;
                rt.sizeDelta = Vector2.zero;
                Image img = rt.gameObject.AddComponent<Image>();
                img.color = new Color(0f, 0f, 0f, 0f);
                img.raycastTarget = true;
                rt.SetAsLastSibling();
                blockerGo = rt.gameObject;
                blockerGo.SetActive(visible);
            }
            catch (Exception ex)
            {
                Debug.Log("[GGBH01] blocker error: " + ex.Message);
            }
        }

        private void BuildAttrPage()
        {
            Transform p = attrPageGo.transform;
            AddText(p, "SearchLabel", "搜索", 12f, 70f, 40f, 26f, 19f, TextAnchor.MiddleLeft, ColDim);
            attrSearchInput = AddField(p, "AttrSearch", "字段 / 中文名 / 数值", 54f, 70f, 250f, 26f);
            AddButton(p, "清空", 310f, 70f, 56f, 26f, 10, 18f);
            AddButton(p, "粘贴", 370f, 70f, 56f, 26f, 11, 18f);

            string[] quick = new string[] { "经验+10万", "仙力点+1000", "道点+1000", "灵石+10万", "回满血" };
            float bw = (616f - 4f * 4f) / 5f;
            for (int i = 0; i < quick.Length; i++)
            {
                AddButton(p, quick[i], 12f + i * (bw + 4f), 102f, bw, 26f, 20 + i, 17f);
            }

            for (int i = 0; i < PageSize; i++)
            {
                Hit h = AddButton(p, "", 12f, 134f + i * 28f, 616f, 26f, 100 + i, 18f, ColRow);
                h.Label.alignment = TextAnchor.MiddleLeft;
                attrRowHits[i] = h;
            }

            AddButton(p, "上一页", 12f, 474f, 80f, 26f, 30, 18f);
            attrPageText = AddText(p, "PageText", "", 100f, 474f, 300f, 26f, 18f, TextAnchor.MiddleLeft, ColDim);
            AddButton(p, "下一页", 410f, 474f, 80f, 26f, 31, 18f);

            attrSelectedLabel = AddText(p, "Selected", "未选择属性", 12f, 506f, 190f, 26f, 18f, TextAnchor.MiddleLeft, ColDim);
            attrEditInput = AddField(p, "AttrEdit", "数值", 206f, 506f, 150f, 26f);
            AddButton(p, "应用", 362f, 506f, 66f, 26f, 40, 18f);
            AddButton(p, "+1000", 432f, 506f, 80f, 26f, 41, 18f);
        }

        private void BuildItemPage()
        {
            Transform p = itemPageGo.transform;
            AddText(p, "SearchLabel", "搜索", 12f, 70f, 40f, 26f, 19f, TextAnchor.MiddleLeft, ColDim);
            itemSearchInput = AddField(p, "ItemSearch", "名称 / ID（中文请粘贴）", 54f, 70f, 250f, 26f);
            AddButton(p, "清空", 310f, 70f, 56f, 26f, 12, 18f);
            AddButton(p, "粘贴", 370f, 70f, 56f, 26f, 13, 18f);

            AddText(p, "IdLabel", "ID", 12f, 102f, 26f, 26f, 19f, TextAnchor.MiddleLeft, ColDim);
            itemIdInput = AddField(p, "ItemId", "物品ID", 40f, 102f, 90f, 26f);
            AddText(p, "CountLabel", "数量", 136f, 102f, 44f, 26f, 19f, TextAnchor.MiddleLeft, ColDim);
            itemCountInput = AddField(p, "ItemCount", "1", 182f, 102f, 70f, 26f);
            itemCountInput.Value = "1";
            AddButton(p, "按ID获取", 258f, 102f, 96f, 26f, 50, 18f);

            itemCountLabel = AddText(p, "ItemCount", "", 12f, 132f, 616f, 24f, 18f, TextAnchor.MiddleLeft, ColDim);

            for (int i = 0; i < PageSize; i++)
            {
                RowVisual rv = new RowVisual();
                rv.Hit = AddButton(p, "获取", 12f, 162f + i * 28f, 70f, 26f, 200 + i, 18f);
                rv.NameText = AddText(p, "ItemName", "", 90f, 162f + i * 28f, 538f, 26f, 18f, TextAnchor.MiddleLeft, ColText);
                itemRows[i] = rv;
            }

            AddButton(p, "上一页", 12f, 502f, 80f, 26f, 60, 18f);
            itemPageText = AddText(p, "PageText", "", 100f, 502f, 300f, 26f, 18f, TextAnchor.MiddleLeft, ColDim);
            AddButton(p, "下一页", 410f, 502f, 80f, 26f, 61, 18f);
        }

        private static RectTransform MakeRect(Transform parent, string name, float x, float y, float w, float h)
        {
            GameObject go = new GameObject(name);
            RectTransform rt = go.AddComponent<RectTransform>();
            rt.SetParent(parent, false);
            rt.anchorMin = new Vector2(0f, 1f);
            rt.anchorMax = new Vector2(0f, 1f);
            rt.pivot = new Vector2(0f, 1f);
            rt.anchoredPosition = new Vector2(x, -y);
            rt.sizeDelta = new Vector2(w, h);
            return rt;
        }

        private Text AddText(Transform parent, string name, string text, float x, float y, float w, float h, float fontSize, TextAnchor align, Color color)
        {
            RectTransform rt = MakeRect(parent, name, x, y, w, h);
            Text t = rt.gameObject.AddComponent<Text>();
            t.font = font;
            t.fontSize = Mathf.RoundToInt(fontSize);
            t.text = text ?? "";
            t.color = color;
            t.alignment = align;
            t.supportRichText = false;
            t.raycastTarget = false;
            t.horizontalOverflow = HorizontalWrapMode.Overflow;
            t.verticalOverflow = VerticalWrapMode.Overflow;
            return t;
        }

        private Hit AddButton(Transform parent, string label, float x, float y, float w, float h, int action, float fontSize, Color? normal = null)
        {
            RectTransform rt = MakeRect(parent, "Btn_" + action, x, y, w, h);
            Image bg = rt.gameObject.AddComponent<Image>();
            Color normalColor = normal.HasValue ? normal.Value : ColBtn;
            bg.color = normalColor;
            bg.raycastTarget = false;
            Text txt = AddText(rt, "Label", label, 0f, 0f, w, h, fontSize, TextAnchor.MiddleCenter, ColText);
            Hit hit = new Hit();
            hit.Action = action;
            hit.Rect = rt;
            hit.Bg = bg;
            hit.Label = txt;
            hit.Normal = normalColor;
            hit.Hover = ColBtnHover;
            hits.Add(hit);
            return hit;
        }

        private UiField AddField(Transform parent, string name, string placeholder, float x, float y, float w, float h)
        {
            RectTransform rt = MakeRect(parent, name, x, y, w, h);
            Image bg = rt.gameObject.AddComponent<Image>();
            bg.color = ColInput;
            bg.raycastTarget = true;
            Text txt = AddText(rt, "Text", "", 7f, 0f, w - 14f, h, 19f, TextAnchor.MiddleLeft, ColText);
            txt.verticalOverflow = VerticalWrapMode.Truncate;
            Text ph = AddText(rt, "Placeholder", placeholder ?? "", 7f, 0f, w - 14f, h, 19f, TextAnchor.MiddleLeft, ColDim);
            ph.fontStyle = FontStyle.Italic;
            ph.verticalOverflow = VerticalWrapMode.Truncate;
            UiField f = new UiField();
            f.Name = name;
            f.Bg = bg;
            f.Text = txt;
            f.Placeholder = ph;
            f.Rect = rt;
            f.PlaceholderText = placeholder ?? "";
            fields.Add(f);
            return f;
        }

        private Camera GetUiCamera()
        {
            Camera cam = null;
            try
            {
                if (g.ui != null && g.ui.canvas != null && g.ui.canvas.renderMode != RenderMode.ScreenSpaceOverlay)
                {
                    cam = g.ui.uiCamera;
                }
            }
            catch { }
            return cam;
        }

        private Hit FindHit(Vector2 screenPos)
        {
            Camera cam = GetUiCamera();
            for (int i = hits.Count - 1; i >= 0; i--)
            {
                Hit h = hits[i];
                if (h.Rect == null || !h.Rect.gameObject.activeInHierarchy) continue;
                if (h.Bg != null && !h.Bg.enabled) continue;
                try
                {
                    if (RectTransformUtility.RectangleContainsScreenPoint(h.Rect, screenPos, cam)) return h;
                }
                catch { }
            }
            return null;
        }

        private UiField FindField(Vector2 screenPos)
        {
            Camera cam = GetUiCamera();
            for (int i = fields.Count - 1; i >= 0; i--)
            {
                UiField f = fields[i];
                if (f == null || f.Rect == null || !f.Rect.gameObject.activeInHierarchy) continue;
                try
                {
                    if (RectTransformUtility.RectangleContainsScreenPoint(f.Rect, screenPos, cam)) return f;
                }
                catch { }
            }
            return null;
        }

        private bool IsInsidePanel(Vector2 screenPos)
        {
            if (panelRt == null) return false;
            try { return RectTransformUtility.RectangleContainsScreenPoint(panelRt, screenPos, GetUiCamera()); }
            catch { return false; }
        }

        private void SetFocus(UiField f)
        {
            activeField = f;
        }

        private void HandleKeyboard()
        {
            UiField f = activeField;
            if (f == null) return;
            if (Input.GetKeyDown(KeyCode.Escape))
            {
                SetFocus(null);
                return;
            }
            if (Input.GetKeyDown(KeyCode.Tab))
            {
                CycleFocus();
                return;
            }
            if (Input.GetKeyDown(KeyCode.Return) || Input.GetKeyDown(KeyCode.KeypadEnter))
            {
                if (f == attrEditInput) ApplyEdit();
                else if (f == itemIdInput || f == itemCountInput) GiveById();
                SetFocus(null);
                return;
            }
            bool ctrl = Input.GetKey(KeyCode.LeftControl) || Input.GetKey(KeyCode.RightControl);
            if (ctrl && Input.GetKeyDown(KeyCode.V))
            {
                PasteInto(f);
                return;
            }
            if (Input.GetKeyDown(KeyCode.Backspace))
            {
                if (f.Value.Length > 0) f.Value = f.Value.Substring(0, f.Value.Length - 1);
                return;
            }
            if (Input.GetKeyDown(KeyCode.Delete))
            {
                f.Value = "";
                return;
            }
            string typed = Input.inputString;
            if (!string.IsNullOrEmpty(typed))
            {
                for (int i = 0; i < typed.Length; i++)
                {
                    char c = typed[i];
                    if (c == '\b' || c == '\n' || c == '\r' || c == '\t' || c < ' ') continue;
                    if (f.Value.Length < 60) f.Value += c;
                }
            }
        }

        private void CycleFocus()
        {
            if (fields.Count == 0) return;
            int start = activeField == null ? -1 : fields.IndexOf(activeField);
            for (int step = 1; step <= fields.Count; step++)
            {
                int idx = (start + step + fields.Count) % fields.Count;
                UiField f = fields[idx];
                if (f != null && f.Rect != null && f.Rect.gameObject.activeInHierarchy)
                {
                    SetFocus(f);
                    return;
                }
            }
        }

        private void RefreshFields()
        {
            for (int i = 0; i < fields.Count; i++)
            {
                UiField f = fields[i];
                if (f == null || f.Bg == null) continue;
                bool focused = (f == activeField);
                f.Bg.color = focused ? ColInputFocus : ColInput;
                bool empty = string.IsNullOrEmpty(f.Value);
                if (f.Placeholder != null) f.Placeholder.gameObject.SetActive(empty && !focused);
                if (f.Text != null)
                {
                    if (empty) f.Text.text = focused ? "|" : "";
                    else f.Text.text = focused ? (f.Value + "|") : f.Value;
                }
            }
        }

        private void LogClickDiagnostics(Vector2 pos)
        {
            if (clickLogged) return;
            clickLogged = true;
            try
            {
                EventSystem es = EventSystem.current;
                if (es == null) { Debug.Log("[GGBH01] click diag: EventSystem null"); return; }
                PointerEventData ped = new PointerEventData(es);
                ped.position = pos;
                Il2CppSystem.Collections.Generic.List<RaycastResult> list = new Il2CppSystem.Collections.Generic.List<RaycastResult>();
                es.RaycastAll(ped, list);
                string names = "";
                for (int i = 0; i < list.Count && i < 4; i++)
                {
                    if (list[i].gameObject == null) continue;
                    names += (names.Length > 0 ? " > " : "") + list[i].gameObject.name + "(" + list[i].depth + ")";
                }
                string cur = es.currentSelectedGameObject != null ? es.currentSelectedGameObject.name : "null";
                Debug.Log("[GGBH01] click diag: overUI=" + es.IsPointerOverGameObject() + " selected=" + cur + " hits=[" + names + "]");
            }
            catch (Exception ex)
            {
                Debug.Log("[GGBH01] click diag error: " + ex.Message);
            }
        }

        private void UpdateHover(Hit hovered)
        {
            for (int i = 0; i < hits.Count; i++)
            {
                Hit h = hits[i];
                if (h.Bg == null) continue;
                Color c = (h == hovered) ? h.Hover : h.Normal;
                if (h == tabAttrHit)
                {
                    c = (tab == 0) ? ColBtnActive : ((h == hovered) ? ColBtnHover : ColBtn);
                }
                else if (h == tabItemHit)
                {
                    c = (tab == 1) ? ColBtnActive : ((h == hovered) ? ColBtnHover : ColBtn);
                }
                h.Bg.color = c;
            }
        }

        private void HandleAction(int action)
        {
            if (action == 1)
            {
                tab = 0;
                attrPageGo.SetActive(true);
                itemPageGo.SetActive(false);
                SetFocus(null);
                return;
            }
            if (action == 2)
            {
                tab = 1;
                attrPageGo.SetActive(false);
                itemPageGo.SetActive(true);
                SetFocus(null);
                EnsureItems();
                return;
            }
            if (action == 10) { attrSearchInput.Value = ""; lastAttrQuery = null; page = 0; return; }
            if (action == 11) { PasteInto(attrSearchInput); return; }
            if (action == 12) { itemSearchInput.Value = ""; lastItemQuery = null; itemPage = 0; return; }
            if (action == 13) { PasteInto(itemSearchInput); return; }
            if (action == 20) { CheatOps.AddExp(100000); status = "经验 +100000"; return; }
            if (action == 21) { CheatOps.AddImmortalPoint(1000); status = "仙力点 +1000"; return; }
            if (action == 22) { CheatOps.AddAbilityPoint(1000); status = "道点 +1000"; return; }
            if (action == 23) { CheatOps.RewardMoney(100000); status = "灵石 +100000"; return; }
            if (action == 24) { CheatOps.FullHeal(); status = "已回满血"; return; }
            if (action == 30) { if (page > 0) page--; return; }
            if (action == 31) { page++; return; }
            if (action == 40) { ApplyEdit(); ClearSelection(); return; }
            if (action == 41) { ApplyEditPlus(1000); ClearSelection(); return; }
            if (action == 50) { GiveById(); return; }
            if (action == 60) { if (itemPage > 0) itemPage--; return; }
            if (action == 61) { itemPage++; return; }
            if (action >= 100 && action < 100 + PageSize)
            {
                SelectAttrRow(action - 100);
                return;
            }
            if (action >= 200 && action < 200 + PageSize)
            {
                GiveItemRow(action - 200);
                return;
            }
        }

        private void SelectAttrRow(int row)
        {
            WorldUnitDynData dyn = CheatOps.Dyn();
            if (dyn == null || filteredAttr == null) return;
            int idx = page * PageSize + row;
            if (idx < 0 || idx >= filteredAttr.Count) return;
            AttrEntry a = filteredAttr[idx];
            DynInt di = GetAttrValue(dyn, a);
            selectedAttr = a.Name;
            attrEditInput.Value = (di != null ? CheatOps.ReadBase(di) : 0).ToString();
            status = "已选择 " + a.Label;
            ClearSelection();
        }

        private void ApplyEdit()
        {
            ApplyEditPlus(0);
        }

        private void ApplyEditPlus(int add)
        {
            if (string.IsNullOrEmpty(selectedAttr)) { status = "请先选择属性"; return; }
            int nv;
            if (!int.TryParse((attrEditInput.Value ?? "").Trim(), out nv)) { status = "请输入整数"; return; }
            WorldUnitDynData dyn = CheatOps.Dyn();
            if (dyn == null) { status = "未找到玩家角色"; return; }
            DynInt di = FindAttr(dyn, selectedAttr);
            if (di == null) { status = "属性不存在"; return; }
            nv += add;
            status = CheatOps.SetAttr(selectedAttr, di, nv);
            attrEditInput.Value = nv.ToString();
        }

        private void GiveById()
        {
            int id, cnt;
            if (!int.TryParse((itemIdInput.Value ?? "").Trim(), out id) || id <= 0)
            {
                status = "请输入正确的物品ID";
                return;
            }
            if (!int.TryParse((itemCountInput.Value ?? "").Trim(), out cnt) || cnt <= 0) cnt = 1;
            CheatOps.GiveItem(id, cnt);
            status = "已请求获得 ID " + id + " x" + cnt;
        }

        private void GiveItemRow(int row)
        {
            if (filteredItem == null) return;
            int idx = itemPage * PageSize + row;
            if (idx < 0 || idx >= filteredItem.Count) return;
            int cnt = 1;
            if (!int.TryParse((itemCountInput.Value ?? "").Trim(), out cnt) || cnt <= 0) cnt = 1;
            ItemEntry it = filteredItem[idx];
            CheatOps.GiveItem(it.Id, cnt);
            status = "已获得 " + it.Name + " x" + cnt;
        }

        private void PasteInto(UiField f)
        {
            try
            {
                string clip = GUIUtility.systemCopyBuffer;
                if (string.IsNullOrEmpty(clip)) { status = "剪贴板为空"; return; }
                clip = clip.Replace("\r", " ").Replace("\n", " ").Trim();
                if (clip.Length > 50) clip = clip.Substring(0, 50);
                f.Value = clip;
                SetFocus(f);
                lastAttrQuery = null;
                lastItemQuery = null;
                status = "已粘贴";
            }
            catch (Exception ex)
            {
                status = "粘贴失败: " + ex.Message;
            }
        }

        private void Refresh()
        {
            RefreshFields();
            if (statusText != null) statusText.text = string.IsNullOrEmpty(status) ? lastError : status;
            if (tab == 0) RefreshAttr();
            else RefreshItem();
        }

        private void RefreshAttr()
        {
            WorldUnitDynData dyn = CheatOps.Dyn();
            if (dyn == null)
            {
                attrSelectedLabel.text = "未找到玩家角色，请先进入存档";
                for (int i = 0; i < PageSize; i++)
                {
                    attrRowHits[i].Label.text = "";
                    attrRowHits[i].Bg.enabled = false;
                }
                attrPageText.text = "";
                return;
            }
            if (attrCache == null) attrCache = BuildAttrs();
            string q = (attrSearchInput.Value ?? "").Trim();
            if (lastAttrQuery != q || filteredAttr == null)
            {
                lastAttrQuery = q;
                page = 0;
                filteredAttr = FilterAttrs(dyn, q);
            }
            int pages = Math.Max(1, (filteredAttr.Count + PageSize - 1) / PageSize);
            if (page >= pages) page = pages - 1;
            if (page < 0) page = 0;
            attrPageText.text = "第 " + (page + 1) + "/" + pages + " 页  共 " + filteredAttr.Count + " 项";

            for (int i = 0; i < PageSize; i++)
            {
                int idx = page * PageSize + i;
                if (idx >= filteredAttr.Count)
                {
                    attrRowHits[i].Label.text = "";
                    attrRowHits[i].Bg.enabled = false;
                    continue;
                }
                AttrEntry a = filteredAttr[idx];
                DynInt di = GetAttrValue(dyn, a);
                int bv = di != null ? CheatOps.ReadBase(di) : 0;
                int vv = di != null ? CheatOps.ReadValue(di) : 0;
                bool sel = selectedAttr == a.Name;
                attrRowHits[i].Label.text = (sel ? "★ " : "") + a.Label + " = " + bv + (vv != bv ? "  [实际 " + vv + "]" : "");
                attrRowHits[i].Label.color = sel ? ColGold : ColText;
                attrRowHits[i].Bg.enabled = true;
            }
            attrSelectedLabel.text = string.IsNullOrEmpty(selectedAttr) ? "未选择属性" : ("修改 " + CheatOps.Label(selectedAttr));
        }

        private void RefreshItem()
        {
            if (itemCache == null || itemCache.Count == 0)
            {
                for (int i = 0; i < PageSize; i++)
                {
                    itemRows[i].NameText.text = "";
                    itemRows[i].Hit.Bg.enabled = false;
                    itemRows[i].Hit.Label.enabled = false;
                }
                itemPageText.text = "";
                itemCountLabel.text = "物品配置尚未加载，请先进入存档";
                return;
            }
            string q = (itemSearchInput.Value ?? "").Trim();
            if (lastItemQuery != q || filteredItem == null)
            {
                lastItemQuery = q;
                itemPage = 0;
                filteredItem = FilterItems(q);
            }
            int pages = Math.Max(1, (filteredItem.Count + PageSize - 1) / PageSize);
            if (itemPage >= pages) itemPage = pages - 1;
            if (itemPage < 0) itemPage = 0;
            itemPageText.text = "第 " + (itemPage + 1) + "/" + pages + " 页  共 " + filteredItem.Count + " 项";
            itemCountLabel.text = "共 " + itemCache.Count + " 项物品";

            for (int i = 0; i < PageSize; i++)
            {
                int idx = itemPage * PageSize + i;
                if (idx >= filteredItem.Count)
                {
                    itemRows[i].NameText.text = "";
                    itemRows[i].Hit.Bg.enabled = false;
                    itemRows[i].Hit.Label.enabled = false;
                    continue;
                }
                ItemEntry it = filteredItem[idx];
                itemRows[i].NameText.text = it.Name + " (ID:" + it.Id + ")";
                itemRows[i].Hit.Bg.enabled = true;
                itemRows[i].Hit.Label.enabled = true;
            }
        }

        private void EnsureItems()
        {
            if (itemCache == null || itemCache.Count == 0)
            {
                itemCache = BuildItems();
                lastItemQuery = null;
            }
        }

        private static List<AttrEntry> BuildAttrs()
        {
            List<AttrEntry> list = new List<AttrEntry>();
            Type t = typeof(WorldUnitDynData);
            HashSet<string> seen = new HashSet<string>();
            try
            {
                PropertyInfo[] props = t.GetProperties(BindingFlags.Public | BindingFlags.Instance);
                foreach (PropertyInfo p in props)
                {
                    if (p.PropertyType != typeof(DynInt)) continue;
                    if (!p.CanRead) continue;
                    if (!seen.Add(p.Name)) continue;
                    AttrEntry e = new AttrEntry();
                    e.Name = p.Name;
                    e.Label = CheatOps.Label(p.Name);
                    e.Prop = p;
                    list.Add(e);
                }
                FieldInfo[] fields = t.GetFields(BindingFlags.Public | BindingFlags.Instance);
                foreach (FieldInfo f in fields)
                {
                    if (f.FieldType != typeof(DynInt)) continue;
                    if (!seen.Add(f.Name)) continue;
                    AttrEntry e = new AttrEntry();
                    e.Name = f.Name;
                    e.Label = CheatOps.Label(f.Name);
                    e.Field = f;
                    list.Add(e);
                }
            }
            catch (Exception ex)
            {
                Debug.LogError("[GGBH01] BuildAttrs error: " + ex);
            }
            list.Sort(delegate (AttrEntry a, AttrEntry b) { return string.CompareOrdinal(a.Label, b.Label); });
            return list;
        }

        private static DynInt GetAttrValue(WorldUnitDynData dyn, AttrEntry e)
        {
            if (dyn == null) return null;
            try
            {
                if (e.Prop != null) return e.Prop.GetValue(dyn, null) as DynInt;
                if (e.Field != null) return e.Field.GetValue(dyn) as DynInt;
            }
            catch { }
            return null;
        }

        private static List<ItemEntry> BuildItems()
        {
            List<ItemEntry> list = new List<ItemEntry>();
            try
            {
                if (g.conf == null) return list;
                ConfItemProps props = g.conf.itemProps;
                if (props == null) return list;

                Il2CppSystem.Collections.Generic.List<ConfItemPropsItem> all = null;
                try
                {
                    PropertyInfo pi = typeof(ConfItemPropsBase).GetProperty("_allConfList", BindingFlags.NonPublic | BindingFlags.Instance);
                    if (pi != null) all = pi.GetValue(props, null) as Il2CppSystem.Collections.Generic.List<ConfItemPropsItem>;
                }
                catch { }
                if (all == null)
                {
                    try
                    {
                        Il2CppSystem.Collections.Generic.IReadOnlyList<ConfItemPropsItem> ro = props.allConfList;
                        if (ro != null)
                        {
                            all = new Il2CppSystem.Collections.Generic.List<ConfItemPropsItem>();
                            for (int i = 0; i < 20000; i++)
                            {
                                ConfItemPropsItem x = null;
                                try { x = ro[i]; } catch { break; }
                                if (x == null) break;
                                all.Add(x);
                            }
                        }
                    }
                    catch { }
                }
                if (all == null) { Debug.LogError("[GGBH01] item list unavailable"); return list; }

                int n = all.Count;
                for (int i = 0; i < n; i++)
                {
                    ConfItemPropsItem it = all[i];
                    if (it == null) continue;
                    ItemEntry e = new ItemEntry();
                    e.Id = it.id;
                    string nm = it.name;
                    try { nm = GameTool.LS(it.name); } catch { }
                    e.Name = string.IsNullOrEmpty(nm) ? ("item_" + it.id) : nm;
                    list.Add(e);
                }
            }
            catch (Exception ex)
            {
                Debug.LogError("[GGBH01] BuildItems error: " + ex);
            }
            return list;
        }

        private List<AttrEntry> FilterAttrs(WorldUnitDynData dyn, string q)
        {
            List<AttrEntry> res = new List<AttrEntry>();
            int qNum;
            bool hasNum = int.TryParse(q, out qNum);
            for (int i = 0; i < attrCache.Count; i++)
            {
                AttrEntry a = attrCache[i];
                if (q.Length == 0) { res.Add(a); continue; }
                if (a.Name.IndexOf(q, StringComparison.OrdinalIgnoreCase) >= 0 || a.Label.IndexOf(q, StringComparison.OrdinalIgnoreCase) >= 0) { res.Add(a); continue; }
                if (hasNum)
                {
                    DynInt di = GetAttrValue(dyn, a);
                    if (di != null && (CheatOps.ReadBase(di) == qNum || CheatOps.ReadValue(di) == qNum)) res.Add(a);
                }
            }
            return res;
        }

        private List<ItemEntry> FilterItems(string q)
        {
            List<ItemEntry> res = new List<ItemEntry>();
            if (q.Length == 0) { res.AddRange(itemCache); return res; }
            for (int i = 0; i < itemCache.Count; i++)
            {
                ItemEntry it = itemCache[i];
                if (it.Name.IndexOf(q, StringComparison.OrdinalIgnoreCase) >= 0 || it.Id.ToString().IndexOf(q, StringComparison.Ordinal) >= 0) res.Add(it);
            }
            return res;
        }

        private static DynInt FindAttr(WorldUnitDynData dyn, string name)
        {
            if (attrCache == null) attrCache = BuildAttrs();
            for (int i = 0; i < attrCache.Count; i++)
            {
                if (attrCache[i].Name == name) return GetAttrValue(dyn, attrCache[i]);
            }
            return null;
        }
    }
}
