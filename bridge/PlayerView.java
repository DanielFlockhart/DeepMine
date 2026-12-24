package deepmine;

import java.util.*;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.entity.*;
import net.minecraft.world.inventory.InventoryMenu;
import net.minecraft.world.item.*;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.phys.*;

// Protocol v2 has its own projection. Never add a replay body, ray, event or stack here.
final class PlayerView {
    private static final int W = 33, H = 19;
    private static final double FOCAL = 17;
    private static final List<EquipmentSlot> ARMOR = List.of(
        EquipmentSlot.HEAD, EquipmentSlot.CHEST, EquipmentSlot.LEGS, EquipmentSlot.FEET);

    private static Object icon(ItemStack item) {
        if (item.isEmpty()) return Map.of("icon", "air", "count", 0);
        return Map.of("icon", BuiltInRegistries.ITEM.getKey(item.getItem()).getPath(),
                      "count", item.getCount());
    }

    static Map<String,Object> observe(int side) {
        ServerPlayer p = Arena.players[side];
        PlayerControls keys = Arena.controls[side];
        var inv = p.getInventory();
        var offhand = icon(p.getOffhandItem());
        var sounds = Arena.heard.get(side);
        if (keys.inventory) {
            List<Object> items = new ArrayList<>();
            for (int slot = InventoryMenu.INV_SLOT_START; slot < InventoryMenu.USE_ROW_SLOT_END; slot++)
                items.add(icon(p.inventoryMenu.getSlot(slot).getItem()));
            return Map.of("screen", "inventory", "cursor", List.of(keys.x, keys.y),
                "items", items, "armor", ARMOR.stream().map(s -> icon(p.getItemBySlot(s))).toList(),
                "offhand", offhand, "sounds", sounds);
        }
        List<Object> hotbar = new ArrayList<>();
        for (int i = 0; i < 9; i++) hotbar.add(icon(inv.getItem(i)));
        var hud = Map.of("health", (int)Math.ceil(p.getHealth()),
            "absorption", (int)Math.ceil(p.getAbsorptionAmount()),
            "food", p.getFoodData().getFoodLevel(), "armor", Math.min(20, p.getArmorValue()),
            "charged", p.getAttackStrengthScale(0) >= 1,
            "selected", inv.getSelectedSlot() + 1, "hotbar", hotbar, "offhand", offhand);
        return Map.of("screen", "play", "hud", hud, "sounds", sounds,
            "view", project(p, Arena.players[1 - side]));
    }

    private static Vec3 right(ServerPlayer p) {
        return Vec3.directionFromRotation(0, p.getYRot() + 90);
    }

    private static boolean blocked(ServerPlayer p, Vec3 eye, Vec3 to) {
        return Arena.level.clip(new ClipContext(eye, to, ClipContext.Block.OUTLINE,
            ClipContext.Fluid.ANY, p)).getType() != HitResult.Type.MISS;
    }

    // A small perspective image, not a depth buffer. Treat even glass, leaves and
    // fluids as occluders. No entity list or information about what is behind a pixel.
    private static List<String> project(ServerPlayer p, ServerPlayer other) {
        if (!p.isAlive() || p.isSleeping() || p.isInWall() || p.isInLava() || p.isInPowderSnow
            || p.hasEffect(MobEffects.BLINDNESS) || p.hasEffect(MobEffects.DARKNESS)
            || p.getItemBySlot(EquipmentSlot.HEAD).is(Items.CARVED_PUMPKIN))
            return Collections.nCopies(H, ".".repeat(W));

        Vec3 eye = p.getEyePosition(), forward = p.getLookAngle(), right = right(p);
        Vec3 up = right.cross(forward);
        double range = p.isUnderWater() ? 3 : 32;
        char[][] image = new char[H][W];
        for (int row = 0; row < H; row++) {
            Vec3 line = forward.scale(FOCAL).add(up.scale(H / 2 - row));
            for (int col = 0; col < W; col++) {
                Vec3 ray = line.add(right.scale(col - W / 2)).normalize();
                image[row][col] = blocked(p, eye, eye.add(ray.scale(range))) ? '#' : '.';
            }
        }
        if (other.isAlive() && !other.isSpectator() && !other.isInvisible()
            && !other.hasEffect(MobEffects.INVISIBILITY) && p.hasLineOfSight(other)) {
            // Sample the visible part of the body. The central sightline alone
            // is insufficient, for example when only the head clears a wall.
            for (int sample = 1; sample < 16; sample++) {
                Vec3 point = other.position().add(0, other.getBbHeight() * sample / 16.0, 0);
                Vec3 delta = point.subtract(eye);
                double depth = delta.dot(forward);
                if (depth < .05 || delta.lengthSqr() > range * range) continue;
                int col = (int)Math.round(W / 2 + FOCAL * delta.dot(right) / depth);
                int row = (int)Math.round(H / 2 - FOCAL * delta.dot(up) / depth);
                if (col < 0 || col >= W || row < 0 || row >= H || blocked(p, eye, point)) continue;
                image[row][col] = 'P';
            }
        }
        // Conservatively mask the lower screen when a large overlay is up.
        if (p.isBlocking() || p.isOnFire())
            for (int row = H / 2 + 1; row < H; row++) Arrays.fill(image[row], '.');
        return Arrays.stream(image).map(String::new).toList();
    }

    static void hear(Entity except, Vec3 source, net.minecraft.sounds.SoundEvent event, float volume) {
        String sound = event.location().getPath();
        String cue;
        if (sound.endsWith(".step")) cue = "step";
        else if (sound.startsWith("entity.player.attack.")) cue = "swing";
        else if (sound.startsWith("entity.player.hurt")) cue = "hurt";
        else if (sound.endsWith(".shoot")) cue = "shot";
        else if (sound.endsWith(".splash")) cue = "splash";
        else if (sound.endsWith(".explode")) cue = "blast";
        else return;

        double range = Math.min(12, event.getRange(volume));
        for (int i = 0; i < 2; i++) {
            ServerPlayer p = Arena.players[i];
            if (p == except || p.distanceToSqr(source) >= range * range) continue;
            Vec3 delta = source.subtract(p.getEyePosition());
            if (delta.lengthSqr() >= range * range) continue;
            double pan = delta.normalize().dot(right(p));
            String side = pan > .35 ? "right" : pan < -.35 ? "left" : "center";
            var cues = Arena.heard.get(i);
            var entry = Map.of("cue", cue, "side", side);
            if (cues.size() < 8 && !cues.contains(entry)) cues.add(entry);
        }
    }
}
