// SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
// SPDX-License-Identifier: Apache-2.0
package cubism53.mcp;

import com.jogamp.opengl.GL;
import com.jogamp.opengl.GL2ES2;
import com.jogamp.opengl.GLContext;
import com.live2d.cubism.doc.model.ACParameterControllableSource;
import com.live2d.cubism.doc.model.CModelSource;
import com.live2d.graphics.CImageResource;
import com.live2d.graphics3d.texture.GRenderTexture;
import com.live2d.graphics3d.texture.GTexture;
import com.live2d.graphics3d.texture.GTexture2D;
import com.live2d.type.Guid;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.nio.IntBuffer;
import java.util.*;
import java.util.function.Consumer;

/**
 * Returns the memory that Cubism leaves allocated after the bridge's work: OpenGL objects, and
 * the copies of a model that an export or a render job makes.
 *
 * <p>Cubism's vertex and index buffer class can replace its GL buffer but never deletes it: when a
 * model instance is rebuilt or discarded, the buffers of its meshes stay allocated, in the share
 * group of the editor's GL contexts, until the editor exits. Rebuilding the instances of a document
 * (which every edit made through the bridge does) leaves one set of buffers behind each time.
 *
 * <p>Cubism also keeps a pool of render targets for each GL object. The pool of an offscreen
 * context outlives the context, with its textures and with everything the context refers to.
 *
 * <p>A copy of a model stays in memory with its images after it is disposed, for three reasons.
 * A copy shares the ids of its objects with the original, and each id refers to the object made
 * with it last, which is the copy's. Cubism's cache of image resources refers to every image that
 * is in use, and each image to its users, past ones included: an image that outlives the copy
 * lists the copy among them, and a texture made for an image of the copy keeps that image in use.
 *
 * <p>Everything here runs on the editor thread.
 */
final class NativeBridgeGl {
    private NativeBridgeGl() {}

    // Cubism's classes are found by their shape, since the names of obfuscated classes and members
    // change between editor builds. What is not found is left alone: nothing here is needed to work.

    /** Cubism's buffer class: a GL buffer name, the GL it was created through, and a way to create it again. */
    private static final Class<?> BUFFER = shaped("com.live2d.graphics3d.mesh.a.", type ->
        Modifier.isAbstract(type.getModifiers()) && only(type, IntBuffer.class) != null && only(type, GL2ES2.class) != null);
    private static final Field BUFFER_NAME = only(BUFFER, IntBuffer.class);
    private static final Field BUFFER_GL = only(BUFFER, GL2ES2.class);
    private static final Method BUFFER_RENEW = action(BUFFER);
    private static final boolean BUFFERS = BUFFER_NAME != null && BUFFER_GL != null && BUFFER_RENEW != null;

    /** Cubism's pool of render targets: a map from GL object to pool, the lock that guards it, and its release. */
    private static final Class<?> POOLS = shaped("com.live2d.graphics3d.rendering.", type ->
        onlyStatic(type, HashMap.class) != null && onlyStatic(type, type) != null && release(type) != null);
    private static final Field POOL_MAP = onlyStatic(POOLS, HashMap.class);
    private static final Field POOL_LOCK = onlyStatic(POOLS, Object.class);
    private static final Field POOL_INSTANCE = POOLS == null ? null : onlyStatic(POOLS, POOLS);
    private static final Method POOL_RELEASE = release(POOLS);
    private static final Field SAMPLER = named(GTexture.class, "glSamplerName");
    private static final Field TEXTURE = named(GTexture.class, "glTextureName");

    /** The users that keep an image resource in use, and the user in each entry. */
    private static final Field RETAINERS = named(CImageResource.class, "retainCounter");
    private static final Field RETAINER_USER = RETAINERS == null ? null : retainerUser();
    /** The users that no longer use an image resource: Cubism keeps them in a list of its own. */
    private static final Field RELEASED = named(CImageResource.class, "releasedRetainUserData_forDebug");
    /** Cubism's cache of image resources: a list of soft references to them. */
    private static final Field CACHE = onlyStatic(CImageResource.class, com.live2d.type.CArrayList.class);
    /** The object made last with an id. Cubism only reads it to describe the id in a dump. */
    private static final Field GUID_OBJECT = named(Guid.class, "debug_instance");
    private static final Map<Class<?>,Optional<Field>> owners = new HashMap<>();

    private static Field retainerUser() {
        for (var nested : CImageResource.class.getDeclaredClasses()) {
            var field = only(nested, com.live2d.graphics.ICImageResourceUser.class);
            if (field != null && only(nested, java.lang.ref.SoftReference.class) == null) return field;
        }
        return null;
    }

    private static final Map<Class<?>,Field[]> fields = new HashMap<>();

    /** The one class named by a single letter in this package that fits. */
    private static Class<?> shaped(String prefix, java.util.function.Predicate<Class<?>> fits) {
        Class<?> found = null;
        for (char letter = 'a'; letter <= 'z'; letter++) {
            Class<?> candidate;
            try { candidate = Class.forName(prefix + letter, false, NativeBridgeGl.class.getClassLoader()); }
            catch (ClassNotFoundException | LinkageError error) { continue; }
            try { if (!fits.test(candidate)) continue; }
            catch (RuntimeException | LinkageError error) { continue; }
            if (found != null) return null;
            found = candidate;
        }
        return found;
    }

    /** The pool's release: its public method taking the graphics state of a context and a flag. */
    private static Method release(Class<?> owner) {
        if (owner == null) return null;
        Method found = null;
        for (var method : owner.getDeclaredMethods()) {
            var parameters = method.getParameterTypes();
            if (!Modifier.isPublic(method.getModifiers()) || Modifier.isStatic(method.getModifiers())
                || method.getReturnType() != void.class || parameters.length != 2
                || parameters[0] != com.live2d.graphics3d.a.class || parameters[1] != boolean.class) continue;
            if (found != null) return null;
            found = method;
        }
        return found;
    }

    private static Field only(Class<?> owner, Class<?> type) { return only(owner, type, false); }
    private static Field onlyStatic(Class<?> owner, Class<?> type) { return only(owner, type, true); }

    /** The one field of this exact type: the fields have obfuscated names, their types do not. */
    private static Field only(Class<?> owner, Class<?> type, boolean isStatic) {
        if (owner == null) return null;
        Field found = null;
        for (var field : owner.getDeclaredFields()) {
            if (field.getType() != type || Modifier.isStatic(field.getModifiers()) != isStatic) continue;
            if (found != null) return null;
            found = field;
        }
        return accessible(found);
    }

    private static Field named(Class<?> owner, String name) {
        try { return accessible(owner.getDeclaredField(name)); }
        catch (NoSuchFieldException error) { return null; }
    }

    private static Field accessible(Field field) {
        try { if (field != null) field.setAccessible(true); }
        catch (RuntimeException error) { return null; }
        return field;
    }

    /** The one public method that takes nothing and returns nothing. */
    private static Method action(Class<?> owner) {
        if (owner == null) return null;
        Method found = null;
        for (var method : owner.getDeclaredMethods()) {
            int modifiers = method.getModifiers();
            if (!Modifier.isPublic(modifiers) || Modifier.isStatic(modifiers) || Modifier.isAbstract(modifiers)
                || method.getReturnType() != void.class || method.getParameterCount() != 0) continue;
            if (found != null) return null;
            found = method;
        }
        return found;
    }

    /**
     * The buffer objects that the given model instances own, found by following references.
     *
     * The search stays inside Cubism's scene and model-instance classes. It stops at what an
     * instance shares with the document or the editor: sources, textures, shaders and views.
     */
    static List<Object> buffers(Iterable<?> roots) {
        var found = new ArrayList<Object>();
        if (!BUFFERS) return found;
        walk(roots, item -> {
            if (BUFFER.isInstance(item)) { found.add(item); return false; }
            if (item instanceof CModelSource || item instanceof ACParameterControllableSource || item instanceof GTexture
                || item instanceof Guid) return false;
            String name = item.getClass().getName();
            return !name.endsWith("Source") && !name.startsWith("com.live2d.cubism.doc.model.texture.") && scene(name);
        });
        return found;
    }

    /**
     * The image resources and the GL textures that a model refers to, in its sources and its
     * instances, with the model's own objects and their ids. An id is not followed to the object
     * made with it last, which may belong to another copy of the model.
     */
    private static void images(CModelSource model, Set<CImageResource> resources, Set<GTexture2D> textures,
                               Set<Object> objects, Set<Guid> ids) {
        walk(List.of(model), item -> {
            if (item instanceof Guid id) { ids.add(id); return false; }
            if (item instanceof CImageResource resource) { resources.add(resource); return false; }
            if (item instanceof GTexture texture) {
                if (texture instanceof GTexture2D image) {
                    textures.add(image);
                    if (image.getSrcImageResource() != null) resources.add(image.getSrcImageResource());
                }
                return false;
            }
            if (item instanceof CModelSource other && other != model) return false;
            String name = item.getClass().getName();
            if (!scene(name) && !name.startsWith("com.live2d.cubism.doc.resources.")
                && !name.startsWith("com.live2d.graphics.cachedImage.")) return false;
            objects.add(item);
            return true;
        });
    }

    /** Whether a class belongs to a model, its instances or their scene, and not to the editor around them. */
    private static boolean scene(String name) {
        if (name.startsWith("com.live2d.graphics3d."))
            return !name.startsWith("com.live2d.graphics3d.view.") && !name.startsWith("com.live2d.graphics3d.shader.");
        if (name.startsWith("com.live2d.cubism.doc.model."))
            return !name.startsWith("com.live2d.cubism.doc.model.exporter.");
        return name.startsWith("com.live2d.type.");
    }

    /**
     * Follows references from the roots, through arrays, collections and the fields of every
     * object that the test accepts. The test sees each object once.
     */
    private static void walk(Iterable<?> roots, java.util.function.Predicate<Object> enter) {
        var seen = Collections.newSetFromMap(new IdentityHashMap<Object,Boolean>());
        var pending = new ArrayDeque<Object>();
        for (var root : roots) if (root != null) pending.push(root);
        while (!pending.isEmpty()) {
            Object item = pending.pop();
            if (!seen.add(item)) continue;
            var type = item.getClass();
            if (type.isArray()) {
                if (!type.getComponentType().isPrimitive())
                    for (Object element : (Object[]) item) if (element != null) pending.push(element);
                continue;
            }
            try {
                if (item instanceof Map<?,?> entries) {
                    for (var entry : entries.entrySet()) {
                        if (entry.getKey() != null) pending.push(entry.getKey());
                        if (entry.getValue() != null) pending.push(entry.getValue());
                    }
                    continue;
                }
                if (item instanceof Collection<?> elements) {
                    for (Object element : elements) if (element != null) pending.push(element);
                    continue;
                }
                if (item instanceof kotlin.Lazy<?> lazy) {
                    if (lazy.isInitialized() && lazy.getValue() != null) pending.push(lazy.getValue());
                    continue;
                }
            } catch (RuntimeException ignored) { continue; }
            if (!type.getName().startsWith("com.live2d.") || !enter.test(item)) continue;
            for (var field : fields(type)) {
                try {
                    Object value = field.get(item);
                    if (value != null) pending.push(value);
                } catch (IllegalAccessException ignored) {}
            }
        }
    }

    private static Field[] fields(Class<?> type) {
        var known = fields.get(type);
        if (known != null) return known;
        var list = new ArrayList<Field>();
        for (Class<?> owner = type; owner != null && owner != Object.class; owner = owner.getSuperclass())
            for (var field : owner.getDeclaredFields()) {
                if (Modifier.isStatic(field.getModifiers()) || field.getType().isPrimitive()) continue;
                if (accessible(field) != null) list.add(field);
            }
        var result = list.toArray(new Field[0]);
        fields.put(type, result);
        return result;
    }

    /**
     * Rebuilds the document's model instances, as Cubism does after a change of structure, and
     * deletes the GL buffers that the rebuild leaves without an owner.
     */
    static void reinitialize(CModelSource source) {
        var before = buffers(source.getModelInstances());
        source.updateModelInstances();
        if (before.isEmpty()) return;
        var kept = Collections.newSetFromMap(new IdentityHashMap<Object,Boolean>());
        kept.addAll(buffers(source.getModelInstances()));
        before.removeIf(kept::contains);
        deleteShared(before);
    }

    /** The model that an object of Cubism's keeps in its one field of that type, or null. */
    static CModelSource modelOf(Object holder) {
        if (holder == null) return null;
        var field = only(holder.getClass(), CModelSource.class);
        try { return field == null ? null : (CModelSource) field.get(holder); }
        catch (IllegalAccessException error) { return null; }
    }

    /**
     * Disposes copies of a model that nothing uses any more, with the GL objects of their model
     * instances and the GL textures made for their images. Never for a document's own model.
     *
     * <p>A texture that Cubism makes for an image keeps the image in use, and disposing the copy
     * does not dispose the texture: the image then stays in Cubism's cache with its pixels, and the
     * copy with it. The images released here are those that a copy refers to and the original does
     * not, and that only textures still keep in use, none of them a texture of the original.
     *
     * <p>An image that the original uses too stays, and only forgets the copy: Cubism lists on
     * each image the users that released it, and that list alone would keep the copy in memory. So
     * would the ids that the copy shares with the original, which are made to forget its objects.
     *
     * @param original the model the copies were made from, whose images and textures are kept
     */
    static void discard(CModelSource original, CModelSource... copies) {
        var buffers = new ArrayList<Object>();
        var resources = Collections.newSetFromMap(new IdentityHashMap<CImageResource,Boolean>());
        var kept = Collections.newSetFromMap(new IdentityHashMap<CImageResource,Boolean>());
        var keptTextures = Collections.newSetFromMap(new IdentityHashMap<GTexture2D,Boolean>());
        var stale = new IdentityHashMap<CImageResource,List<GTexture2D>>();
        var textures = Collections.newSetFromMap(new IdentityHashMap<GTexture2D,Boolean>());
        var discarded = Collections.newSetFromMap(new IdentityHashMap<CModelSource,Boolean>());
        var ownObjects = Collections.newSetFromMap(new IdentityHashMap<Object,Boolean>());
        var copiedObjects = Collections.newSetFromMap(new IdentityHashMap<Object,Boolean>());
        var ids = Collections.newSetFromMap(new IdentityHashMap<Guid,Boolean>());
        for (var copy : copies) if (copy != null && copy != original) discarded.add(copy);
        try {
            boolean images = !discarded.isEmpty() && original != null && RETAINERS != null && RETAINER_USER != null;
            if (images) {
                try {
                    images(original, kept, keptTextures, ownObjects, ids);
                    for (var copy : discarded)
                        images(copy, resources, Collections.newSetFromMap(new IdentityHashMap<>()), copiedObjects, ids);
                } catch (RuntimeException error) { images = false; }
            }
            for (var copy : discarded) {
                try { buffers.addAll(buffers(copy.getModelInstances())); } catch (RuntimeException ignored) {}
                try { copy.dispose(); }
                catch (RuntimeException error) { System.err.println("Cubism53 bridge: " + error); }
            }
            forget(discarded);
            if (images) {
                copiedObjects.removeAll(ownObjects);
                forget(ids, copiedObjects);
                for (var resource : resources) {
                    if (kept.contains(resource) || resource.isDisposed()) continue;
                    var users = textureUsers(resource);
                    if (users == null || users.isEmpty() || !Collections.disjoint(users, keptTextures)) continue;
                    stale.put(resource, users);
                    textures.addAll(users);
                }
            }
        } finally {
            withSharedContext(gl -> {
                delete(gl, buffers, null);
                for (var texture : textures) deleteTexture(gl, texture);
            });
            for (var entry : stale.entrySet())
                for (var texture : entry.getValue()) {
                    try { entry.getKey().releaseResource(texture); }
                    catch (RuntimeException error) { System.err.println("Cubism53 bridge: " + error); }
                }
            releaseOrphanedRenderTargets();
        }
    }

    /** The image resources in Cubism's cache that are not disposed. */
    private static List<CImageResource> cached() {
        var resources = new ArrayList<CImageResource>();
        if (CACHE == null) return resources;
        try {
            for (Object entry : List.copyOf((List<?>) CACHE.get(null))) {
                var reference = entry == null ? null : only(entry.getClass(), java.lang.ref.SoftReference.class);
                if (reference != null && reference.get(entry) instanceof java.lang.ref.SoftReference<?> soft
                        && soft.get() instanceof CImageResource resource && !resource.isDisposed()) resources.add(resource);
            }
        } catch (ReflectiveOperationException | RuntimeException ignored) {}
        return resources;
    }

    /** Takes these models' objects out of every cached image's list of the users that released it. */
    private static void forget(Set<CModelSource> models) {
        if (RELEASED == null || RETAINER_USER == null || models.isEmpty()) return;
        try {
            for (var resource : cached()) {
                if (!(RELEASED.get(resource) instanceof List<?> users)) continue;
                users.removeIf(user -> {
                    try { return models.contains(owner(RETAINER_USER.get(user))); }
                    catch (IllegalAccessException | RuntimeException error) { return false; }
                });
            }
        } catch (ReflectiveOperationException | RuntimeException ignored) {}
    }

    /** Makes each id forget the object made with it last, when that is one of these objects. */
    private static void forget(Set<Guid> ids, Set<Object> objects) {
        if (GUID_OBJECT == null) return;
        try {
            for (var id : ids) {
                Object made = GUID_OBJECT.get(id);
                if (made != null && objects.contains(made)) GUID_OBJECT.set(id, null);
            }
        } catch (IllegalAccessException | RuntimeException ignored) {}
    }

    /** The model that a user of an image belongs to: its one field of that type, or null. */
    private static CModelSource owner(Object user) throws IllegalAccessException {
        if (user == null) return null;
        var field = owners.computeIfAbsent(user.getClass(), type -> {
            for (Class<?> c = type; c != null && c != Object.class; c = c.getSuperclass()) {
                var found = only(c, CModelSource.class);
                if (found != null) return Optional.of(found);
            }
            return Optional.empty();
        });
        return field.isPresent() ? (CModelSource) field.get().get(user) : null;
    }

    /** The textures that keep an image in use, or null when anything else does too. */
    private static List<GTexture2D> textureUsers(CImageResource resource) {
        var textures = new ArrayList<GTexture2D>();
        try {
            for (Object entry : (List<?>) RETAINERS.get(resource)) {
                if (!(RETAINER_USER.get(entry) instanceof GTexture2D texture)) return null;
                textures.add(texture);
            }
        } catch (ReflectiveOperationException | RuntimeException error) { return null; }
        return textures;
    }

    private static void deleteTexture(GL gl, GTexture texture) {
        try {
            deleteTexture(gl, texture.getGlTextureName());
            int sampler = SAMPLER == null ? 0 : SAMPLER.getInt(texture);
            if (sampler > 0 && gl.isGL3()) gl.getGL3().glDeleteSamplers(1, new int[]{sampler}, 0);
            if (SAMPLER != null) SAMPLER.setInt(texture, 0);
            if (TEXTURE != null) TEXTURE.setInt(texture, 0);
        } catch (IllegalAccessException | RuntimeException ignored) {}
    }

    /**
     * The names of the GL buffers that hold data, in the share group of the editor's contexts, as
     * JOGL tracks them. Null when they cannot be read.
     */
    static BitSet bufferNames() {
        try {
            var context = sharedContext();
            if (context == null) return null;
            Object tracker = context.getClass().getMethod("getBufferObjectTracker").invoke(context);
            var field = only(tracker.getClass(), com.jogamp.common.util.IntObjectHashMap.class);
            if (field == null) return null;
            var names = new BitSet();
            synchronized (tracker) {
                // JOGL keeps the name of a deleted buffer, without its storage, and GL hands the name out again.
                for (var entry : (com.jogamp.common.util.IntObjectHashMap) field.get(tracker))
                    if (entry.getValue() != null) names.set(entry.getKey());
            }
            return names;
        } catch (ReflectiveOperationException | RuntimeException error) { return null; }
    }

    /**
     * Deletes the GL buffers made since the names were read, apart from those of the given model
     * instances. For work that ran on the editor thread from start to end and whose own models are
     * disposed: Cubism draws them through offscreen contexts and leaves their buffers allocated.
     */
    static void deleteBuffersSince(BitSet before, Iterable<?> keptInstances) {
        if (before == null || !BUFFERS) return;
        var made = bufferNames();
        if (made == null) return;
        made.andNot(before);
        try {
            for (Object buffer : buffers(keptInstances)) {
                var holder = (IntBuffer) BUFFER_NAME.get(buffer);
                if (holder != null && holder.capacity() > 0 && holder.get(0) > 0) made.clear(holder.get(0));
            }
        } catch (IllegalAccessException | RuntimeException error) { return; }
        var names = made.stream().toArray();
        if (names.length > 0) withSharedContext(gl -> gl.glDeleteBuffers(names.length, names, 0));
    }

    /** Deletes the buffers through a context of the editor's share group, made current for the call. */
    static void deleteShared(Collection<Object> buffers) {
        if (!buffers.isEmpty()) withSharedContext(gl -> delete(gl, buffers, null));
    }

    /**
     * Deletes the GL buffers of these objects through the current context, and marks each object to
     * create its buffer again, so that one still drawn afterwards works as before.
     *
     * @param context when not null, only the buffers created in this context
     */
    static void delete(GL gl, Collection<Object> buffers, GLContext context) {
        if (!BUFFERS) return;
        var names = new int[buffers.size()];
        var owners = new ArrayList<Object>(buffers.size());
        var holders = new ArrayList<IntBuffer>(buffers.size());
        int count = 0;
        for (Object buffer : buffers) {
            try {
                var holder = (IntBuffer) BUFFER_NAME.get(buffer);
                var creator = (GL) BUFFER_GL.get(buffer);
                if (holder == null || creator == null || holder.capacity() < 1 || holder.get(0) == 0) continue;
                if (context != null && creator.getContext() != context) continue;
                names[count++] = holder.get(0);
                owners.add(buffer);
                holders.add(holder);
            } catch (IllegalAccessException ignored) {}
        }
        if (count == 0) return;
        gl.glDeleteBuffers(count, names, 0);
        for (int i = 0; i < count; i++) {
            try {
                holders.get(i).put(0, 0);
                BUFFER_RENEW.invoke(owners.get(i));
            } catch (ReflectiveOperationException | RuntimeException ignored) {}
        }
    }

    /** The context that every editor context shares its objects with. */
    private static GLContext sharedContext() {
        var shaders = com.live2d.graphics3d.shader.A.a;
        var drawable = shaders.a(shaders.c());
        return drawable == null ? null : drawable.getContext();
    }

    private static void withSharedContext(Consumer<GL> work) {
        GLContext context;
        try { context = sharedContext(); }
        catch (RuntimeException error) { return; }
        if (context == null || !context.isCreated()) return;
        var previous = GLContext.getCurrent();
        if (previous == context) { work.accept(context.getGL()); return; }
        if (previous != null) previous.release();
        try {
            if (context.makeCurrent() == GLContext.CONTEXT_NOT_CURRENT) return;
            try { work.accept(context.getGL()); }
            finally { context.release(); }
        } finally {
            if (previous != null) previous.makeCurrent();
        }
    }

    /**
     * Empties Cubism's pool of render targets for the context being drawn or disposed, through
     * Cubism's own routine, which also drops the pool once none of its targets is in use.
     */
    static void releaseRenderTargets(com.live2d.graphics3d.a graphics) {
        if (POOL_RELEASE == null || POOL_INSTANCE == null) return;
        try { POOL_RELEASE.invoke(POOL_INSTANCE.get(null), graphics, true); }
        catch (ReflectiveOperationException | RuntimeException ignored) {}
    }

    /**
     * Drops the pools of render targets whose context has been destroyed. Their textures and
     * samplers belong to the share group and are deleted through it; their framebuffers went with
     * the context.
     */
    static void releaseOrphanedRenderTargets() {
        if (POOL_MAP == null || POOL_LOCK == null) return;
        var orphaned = new ArrayList<GRenderTexture>();
        try {
            @SuppressWarnings("unchecked")
            var all = (HashMap<GL,Object>) POOL_MAP.get(null);
            synchronized (POOL_LOCK.get(null)) {
                var entries = all.entrySet().iterator();
                while (entries.hasNext()) {
                    var entry = entries.next();
                    var context = entry.getKey().getContext();
                    if (context != null && context.isCreated()) continue;
                    for (Object target : targetsOf(entry.getValue()))
                        for (var field : target.getClass().getDeclaredFields())
                            if (field.getType() == GRenderTexture.class && accessible(field) != null
                                    && field.get(target) instanceof GRenderTexture texture) orphaned.add(texture);
                    entries.remove();
                }
            }
        } catch (ReflectiveOperationException | RuntimeException error) { return; }
        if (!orphaned.isEmpty())
            withSharedContext(gl -> {
                for (var target : orphaned) {
                    deleteTexture(gl, target.getGlStencilBufferName());
                    deleteTexture(gl, target);
                }
            });
    }

    /** Both sets of a pool: the targets that are free and those handed out. */
    private static List<Object> targetsOf(Object pool) throws ReflectiveOperationException {
        var targets = new ArrayList<Object>();
        for (var field : pool.getClass().getDeclaredFields()) {
            if (field.getType() != HashSet.class || Modifier.isStatic(field.getModifiers())) continue;
            field.setAccessible(true);
            if (field.get(pool) instanceof HashSet<?> set) for (Object target : set) if (target != null) targets.add(target);
        }
        return targets;
    }

    /**
     * Adds to an offscreen context a listener that runs the work while the context is disposed,
     * current for the last time.
     */
    static void onDispose(com.live2d.graphics3d.view.glWrapper.a wrapper, Consumer<com.live2d.graphics3d.a> work) {
        for (var method : wrapper.getClass().getMethods()) {
            if (!method.getName().equals("addGLCallback") || method.getParameterCount() != 1) continue;
            var listener = method.getParameterTypes()[0];
            if (!listener.isInterface()) continue;
            Object proxy = java.lang.reflect.Proxy.newProxyInstance(listener.getClassLoader(), new Class<?>[]{listener},
                (self, called, arguments) -> {
                    switch (called.getName()) {
                        case "dispose3d": if (arguments[0] instanceof com.live2d.graphics3d.a graphics) work.accept(graphics); return null;
                        case "hashCode": return System.identityHashCode(self);
                        case "equals": return self == arguments[0];
                        case "toString": return "NativeBridgeGl.onDispose";
                        default: return null;
                    }
                });
            try { method.invoke(wrapper, proxy); }
            catch (ReflectiveOperationException | RuntimeException ignored) {}
            return;
        }
    }

    private static void deleteTexture(GL gl, int name) {
        if (name > 0) gl.glDeleteTextures(1, new int[]{name}, 0);
    }
}
