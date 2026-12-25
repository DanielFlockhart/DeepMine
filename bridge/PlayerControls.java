package deepmine;

import carpet.fakes.ServerPlayerInterface;
import carpet.helpers.EntityPlayerActionPack;
import carpet.helpers.EntityPlayerActionPack.Action;
import carpet.helpers.EntityPlayerActionPack.ActionType;
import com.google.gson.JsonObject;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.component.DataComponents;
import net.minecraft.network.protocol.game.ServerboundPlayerActionPacket;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.inventory.InventoryMenu;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.phys.HitResult;

// One independent input device per fighter. Only validated v2 key states reach this class.
final class PlayerControls {
    private static final ActionType[] BUTTONS = {ActionType.ATTACK, ActionType.USE, ActionType.JUMP};
    private final boolean[] held = new boolean[3];
    boolean inventory;
    int x, y;

    private void buttons(EntityPlayerActionPack pack, boolean... next) {
        for (int j = 0; j < BUTTONS.length; j++) {
            if (held[j] == next[j]) continue;
            // Carpet continuous attack only mines. Interval clicks can also strike entities.
            Action action = BUTTONS[j] == ActionType.ATTACK ? Action.interval(1) : Action.continuous();
            pack.start(BUTTONS[j], next[j] ? action : null);
            held[j] = next[j];
        }
    }

    void apply(ServerPlayer p, JsonObject a) {
        EntityPlayerActionPack pack = ((ServerPlayerInterface)p).getActionPack();
        int dx = a.get("mouseX").getAsInt(), dy = a.get("mouseY").getAsInt();
        int key = a.get("slot").isJsonNull() ? 0 : a.get("slot").getAsInt();
        boolean toggle = a.get("inventory").getAsBoolean();
        if (inventory || toggle) {
            pack.stopMovement();
            buttons(pack, false, false, false);
            if (toggle) {
                inventory = !inventory;
                x = 81;
                y = 27;
                if (p.isUsingItem()) p.releaseUsingItem();
            } else {
                x = Math.clamp(x + dx, 0, 161);
                y = Math.clamp(y + dy, 0, 71);
                if (key >= 1 && key <= 9) {
                    int hovered = InventoryMenu.INV_SLOT_START + y / 18 * 9 + x / 18;
                    p.inventoryMenu.clicked(hovered, key - 1, ContainerInput.SWAP, p);
                }
            }
            return;
        }

        pack.turn(dx * .15f, dy * .15f);
        int forward = a.get("forward").getAsInt();
        boolean sneak = a.get("sneak").getAsBoolean();
        boolean sprint = a.get("sprint").getAsBoolean() && forward > 0 && !sneak
            && p.getFoodData().getFoodLevel() > 6 && !p.isUsingItem()
            && !p.hasEffect(MobEffects.BLINDNESS) && !p.horizontalCollision;
        pack.setForward(forward).setStrafing(a.get("strafe").getAsInt());
        pack.setSneaking(sneak).setSprinting(sprint);
        // Use the regular number-key handler so a slot change cancels main-hand use.
        if (key >= 1 && key <= 9)
            new ServerboundSetCarriedItemPacket(key - 1).handle(p.connection);
        if (a.get("swap").getAsBoolean()) pack.start(ActionType.SWAP_HANDS, Action.once());
        if (a.get("drop").getAsBoolean()) pack.start(ActionType.DROP_ITEM, Action.once());

        boolean jump = a.get("jump").getAsBoolean();
        if (jump && !held[2] && !p.onGround() && !p.isInWater() && !p.isInLava())
            p.tryToStartFallFlying();
        boolean attack = a.get("attack").getAsBoolean();
        boolean use = a.get("use").getAsBoolean();
        // Carpet's normal click targets a block or one entity. Java sends a separate
        // jab for piercing weapons, even in empty air, so the server can apply Lunge.
        boolean jab = attack && p.getMainHandItem().has(DataComponents.PIERCING_WEAPON);
        boolean click = attack && !jab && (Arena.rules.get("mine").getAsBoolean()
            || p.pick(4.5, 1, false).getType() != HitResult.Type.BLOCK);
        if (!Arena.rules.get("place").getAsBoolean()
            && (p.getMainHandItem().getItem() instanceof BlockItem
                || p.getOffhandItem().getItem() instanceof BlockItem)) use = false;
        buttons(pack, click, use, jump);
        if (jab && !p.isUsingItem() && !p.cannotAttackWithItem(p.getMainHandItem(), 0))
            new ServerboundPlayerActionPacket(ServerboundPlayerActionPacket.Action.STAB,
                BlockPos.ZERO, Direction.DOWN).handle(p.connection);
    }
}
