using System;
using System.Reflection;
using UnityEngine;

namespace MOD_GGBH01
{
    public static class CheatOps
    {
        public static WorldUnitBase Player()
        {
            if (g.world == null) return null;
            return g.world.playerUnit;
        }

        public static WorldUnitDynData Dyn()
        {
            WorldUnitBase p = Player();
            if (p == null) return null;
            WorldUnitData d = p.data;
            if (d == null) return null;
            return d.dynUnitData;
        }

        public static void Tip(string text)
        {
            try { UITipItem.AddTip(text); } catch { }
        }

        public static int ReadBase(DynInt v)
        {
            if (v == null) return 0;
            try { return v.baseValue; } catch { return 0; }
        }

        public static int ReadValue(DynInt v)
        {
            if (v == null) return 0;
            try { return v.value; } catch { return 0; }
        }

        public static string Label(string fieldName)
        {
            string cn;
            if (DynNames.Map.TryGetValue(fieldName, out cn)) return cn + " [" + fieldName + "]";
            return fieldName;
        }

        public static void AddExp(int amount)
        {
            WorldUnitBase p = Player();
            WorldUnitDynData dyn = Dyn();
            if (p == null || dyn == null) { Tip("没有玩家角色，请先进入存档"); return; }
            int before = dyn.exp.baseValue;
            if (amount > 0)
            {
                DramaFunctionData fd = new DramaFunctionData(p);
                fd.unitA = p;
                DramaFunctionTool.OptionsFunction("addExp_0_" + amount + "_" + amount, fd);
            }
            int after = dyn.exp.baseValue;
            if (after <= before && amount > 0)
            {
                dyn.exp.baseValue = before + amount;
                after = dyn.exp.baseValue;
                Debug.Log("[GGBH01] addExp fallback direct: " + before + " -> " + after);
            }
            else if (amount < 0 || (amount > 0 && after != before + amount))
            {
                dyn.exp.baseValue = before + amount;
                after = dyn.exp.baseValue;
            }
            Debug.Log("[GGBH01] exp " + before + " -> " + after);
            Tip("经验 " + (amount >= 0 ? "+" : "") + amount + "，当前 " + after);
        }

        public static void AddImmortalPoint(int amount)
        {
            WorldUnitBase p = Player();
            WorldUnitDynData dyn = Dyn();
            if (p == null || dyn == null) { Tip("没有玩家角色，请先进入存档"); return; }
            int before = dyn.immortalPoint.baseValue;
            if (amount <= 0)
            {
                Tip("仙力点只支持增加");
                return;
            }
            DramaFunctionData fd = new DramaFunctionData(p);
            fd.unitA = p;
            DramaFunctionTool.OptionsFunction("unitAddImmortalPoint_0_" + amount, fd);
            int after = dyn.immortalPoint.baseValue;
            Debug.Log("[GGBH01] immortalPoint " + before + " -> " + after);
            Tip("仙力点 +" + amount + "，当前 " + after);
        }

        public static void AddAbilityPoint(int amount)
        {
            WorldUnitDynData dyn = Dyn();
            if (dyn == null) { Tip("没有玩家角色，请先进入存档"); return; }
            int before = dyn.abilityPoint.baseValue;
            dyn.abilityPoint.baseValue = before + amount;
            Debug.Log("[GGBH01] abilityPoint " + before + " -> " + dyn.abilityPoint.baseValue);
            Tip("道点 " + (amount >= 0 ? "+" : "") + amount + "，当前 " + dyn.abilityPoint.baseValue);
        }

        public static void RewardMoney(int amount)
        {
            WorldUnitBase p = Player();
            if (p == null || p.data == null) { Tip("没有玩家角色，请先进入存档"); return; }
            p.data.RewardPropMoney(amount);
            Debug.Log("[GGBH01] RewardPropMoney(" + amount + ")");
            Tip("灵石 +" + amount);
        }

        public static void GiveItem(int id, int count)
        {
            WorldUnitBase p = Player();
            if (p == null || p.data == null) { Tip("没有玩家角色，请先进入存档"); return; }
            if (count <= 0) count = 1;
            p.data.RewardPropItem(id, count, false);
            string itemName = "ID " + id;
            try
            {
                ConfItemPropsItem it = g.conf.itemProps.GetItem(id);
                if (it != null) itemName = GameTool.LS(it.name);
            }
            catch { }
            Debug.Log("[GGBH01] RewardPropItem(" + id + ", " + count + ") " + itemName);
            Tip("已获取: " + itemName + " x" + count);
        }

        public static string SetAttr(string fieldName, DynInt v, int newValue)
        {
            if (v == null) return "属性不存在";
            int before = ReadBase(v);
            if (fieldName == "exp")
            {
                int delta = newValue - before;
                if (delta != 0) AddExp(delta);
                return "经验已设置为 " + ReadBase(v);
            }
            if (fieldName == "immortalPoint")
            {
                int delta = newValue - before;
                if (delta > 0) AddImmortalPoint(delta);
                else if (delta == 0) return "仙力点已是 " + before;
                else return "仙力点只支持增加";
                return "仙力点已设置为 " + ReadBase(v);
            }
            try
            {
                v.baseValue = newValue;
            }
            catch (Exception ex)
            {
                Debug.LogError("[GGBH01] SetAttr error: " + ex);
                return "设置失败";
            }
            int after = ReadBase(v);
            Debug.Log("[GGBH01] " + fieldName + ": " + before + " -> " + after);
            Tip(Label(fieldName) + " = " + after);
            return Label(fieldName) + " 已设置为 " + after;
        }

        public static void FullHeal()
        {
            WorldUnitDynData dyn = Dyn();
            if (dyn == null) { Tip("没有玩家角色，请先进入存档"); return; }
            try
            {
                dyn.hp.baseValue = dyn.hpMax.baseValue;
                Tip("体力已回满");
            }
            catch { }
        }

        public static void GodStats()
        {
            WorldUnitDynData dyn = Dyn();
            if (dyn == null) { Tip("没有玩家角色，请先进入存档"); return; }
            dyn.hp.baseValue = 999999;
            dyn.hpMax.baseValue = 999999;
            dyn.defense.baseValue = 999999;
            try { dyn.attack.baseValue = 999999; } catch { }
            Debug.Log("[GGBH01] god stats applied");
            Tip("无敌属性已应用 (体力/上限/防御/攻击 99万)");
        }
    }
}
